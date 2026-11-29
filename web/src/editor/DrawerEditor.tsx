import { Fragment, ReactNode, useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
	ArrowArcLeft,
	ArrowArcRight,
	ArrowsHorizontal,
	ArrowsVertical,
	Barcode,
	CalendarBlank,
	CaretLeft,
	CheckSquare,
	Columns,
	Copy,
	CornersOut,
	Cursor,
	Eye,
	EyeSlash,
	Flask,
	FloppyDisk,
	GridFour,
	Hand,
	Hash,
	IdentificationCard,
	Image as ImageIcon,
	Info,
	Keyboard,
	ListNumbers,
	Lock,
	LockSimpleOpen,
	MagicWand,
	Magnet,
	MagnifyingGlassMinus,
	MagnifyingGlassPlus,
	NumberSquareOne,
	QrCode,
	RadioButton,
	Signature,
	TextAa,
	Textbox,
	Trash,
	UploadSimple,
	Warning,
	NotePencil,
} from "@phosphor-icons/react";
import { errorMessage } from "../api/http";
import {
	alignDraft,
	autodetectPage,
	changeTemplateSheet,
	draftPageUrl,
	draftReferenceFullUrl,
	draftReferenceUrl,
	getDrawerCapabilities,
	proposeField,
	saveDraftTemplate,
	snapZone,
	templateReferenceFullUrl,
	uploadDocument,
	type AlignMode,
	type AlignResult,
	type DraftInfo,
	type Proposal,
	type SheetChange,
	type SheetMatch,
} from "../api/drawer";
import { getMeta, getTemplate, referenceUrl, saveTemplate, validateTemplate, type BubbleField, type FieldKind, type ResultColumn, type TemplateDocument, type Zone, type ZoneKind } from "../api/platform";
import { ColumnOrderDialog } from "../components/ColumnOrder";
import { TestDialog } from "../components/TestDialog";
import { LayerColumnsDialog } from "./LayerColumns";
import { GuideLink } from "../guide/GuideLink";
import { useLeaveGuard } from "../lib/leaveGuard";
import { anchoredLayout, columnsForLayers, hasHidden, hiddenOf, isDefaultLayout, layersForColumns, layoutRows, titlesOf, toLayout, withColumnsAfterCorrection } from "../lib/resultColumns";
import { TemplateConflictDialog } from "./TemplateConflictDialog";
import { changedSince, saveWithoutOverwriting, type Loaded, type SaveOutcome, type TemplateApi } from "./templateSaves";
import { navigate } from "../lib/router";
import { useApp } from "../lib/store";
import { Button, DefaultsButton, EmptyState, IconButton, Notice, Segmented, Spinner, useConfirm } from "../ui";
import { LayerRow, LinkToggle, PanelSplit, scrollLayerIntoView, ShortcutsDialog, ToolRail, unionBox, useStoredState, type RailSection, type ShortcutGroup } from "../ui/workspace";
import { EditorCanvas, MAX_SCALE, MIN_SCALE, type CanvasApi } from "./EditorCanvas";
import {
	ALIGN_COMMANDS,
	FieldInspector,
	fieldDefaultsPatch,
	fieldIsDefault,
	MultiInspector,
	READ_ONLY_REASON,
	TemplateSettings,
	ZoneInspector,
	zoneDefaultsPatch,
	zoneIsDefault,
	type AlignEdge,
} from "./Inspector";
import {
	answerLabels,
	blankDocument,
	clampInto,
	clampRect,
	FIELD_TOOLS,
	fieldBounds,
	fieldColumns,
	columnWriters,
	fieldCount,
	fieldSummary,
	fitFieldToRect,
	gridPatch,
	innerBoxes,
	itemColumns,
	kindDefaults,
	layerSequence,
	linkedSize,
	movedInnerBoxes,
	movedKeys,
	newId,
	newOverlap,
	nextQuestionNumber,
	plural,
	refKey,
	renameAutoZones,
	renamedColumns,
	renamePatch,
	resultColumns,
	usedColumns,
	usedNames,
	windowValueColumns,
	withRenamedColumns,
	withUniqueName,
	ZONE_TOOLS,
	zoneLimits,
	type ItemRef,
	type Rect,
	type ToolKind,
} from "./model";

/** The agent calls a drawer save goes through (templateSaves.ts: never over a template saved elsewhere meanwhile). */
const TEMPLATE_API: TemplateApi = { save: (document, id, sheet, revision) => saveTemplate(document, id, sheet, revision), load: (id) => getTemplate(id) };

/** Share of the smaller rectangle covered by the intersection of two [x, y, w, h] rectangles. */
function overlapShare(a: [number, number, number, number], b: [number, number, number, number]): number {
	const w = Math.min(a[0] + a[2], b[0] + b[2]) - Math.max(a[0], b[0]);
	const h = Math.min(a[1] + a[3], b[1] + b[3]) - Math.max(a[1], b[1]);
	if (w <= 0 || h <= 0) return 0;
	return (w * h) / Math.max(1, Math.min(a[2] * a[3], b[2] * b[3]));
}

/** How a new sheet lines up with the template's current picture, in words (api/drawer SheetMatch). */
function sheetMatchText(match: SheetMatch): string {
	const share = match.score === null ? "" : `${Math.round(match.score * 100)}%`;
	switch (match.level) {
		case "good":
			return `It lines up with the template's current picture (${share}).`;
		case "low":
			return `It lines up with only ${share} of the template's current picture: check that the fields sit on the bubbles.`;
		case "poor":
			return `It lines up with only ${share} of the template's current picture, so it looks like another sheet design (another scan of the same sheet lines up with 60% or more).`;
		default:
			return "The template had no picture to compare it with: check that the fields sit on the bubbles.";
	}
}

/** Same content: an edit that changes nothing is not an undo step. */
function sameDocument(a: TemplateDocument, b: TemplateDocument): boolean {
	return a === b || JSON.stringify(a) === JSON.stringify(b);
}

/** Resolves true when an image loads (used to fall back when a template has no surrounding scan). */
function imageLoads(url: string): Promise<boolean> {
	return new Promise((resolve) => {
		const image = new Image();
		image.onload = () => resolve(true);
		image.onerror = () => resolve(false);
		image.src = url;
	});
}

const TOOL_ICONS: Record<string, JSX.Element> = {
	select: <Cursor size={18} />,
	hand: <Hand size={18} />,
	mcq: <ListNumbers size={18} />,
	id: <IdentificationCard size={18} />,
	alpha: <TextAa size={18} />,
	date: <CalendarBlank size={18} />,
	choice: <RadioButton size={18} />,
	matrix: <GridFour size={18} />,
	numeric: <Hash size={18} />,
	truefalse: <CheckSquare size={18} />,
	grid: <GridFour size={18} />,
	integer: <Hash size={18} />,
	barcode: <Barcode size={18} />,
	qr: <QrCode size={18} />,
	icr: <NumberSquareOne size={18} />,
	handwriting: <Signature size={18} />,
	image: <ImageIcon size={18} />,
	correction: <NotePencil size={18} />,
};

const DEFAULT_GRID: Record<FieldKind, [number, number]> = {
	mcq: [10, 4],
	truefalse: [10, 2],
	integer: [5, 10],
	matrix: [4, 5],
	numeric: [10, 5],
	id: [10, 6],
	alpha: [26, 15],
	date: [10, 8],
	choice: [1, 3],
	grid: [4, 4],
};

const DEFAULT_NAMES: Record<FieldKind, string> = {
	mcq: "Questions",
	truefalse: "True/False",
	integer: "Integer answers",
	matrix: "Matrix",
	numeric: "Numeric answer",
	id: "Roll No",
	alpha: "Name",
	date: "Date",
	choice: "Choice",
	grid: "Grid",
};

const ZONE_LABEL: Record<ZoneKind, string> = Object.fromEntries(ZONE_TOOLS.map((tool) => [tool.kind, tool.label])) as Record<ZoneKind, string>;

const SHORTCUTS: ShortcutGroup[] = [
	{
		title: "Tools",
		items: [
			{ keys: ["V"], label: "Select and move" },
			{ keys: ["H", "Space"], label: "Hand: move around the sheet (hold Space)" },
			...FIELD_TOOLS.map((tool) => ({ keys: [tool.key.toUpperCase()], label: tool.label })),
			...ZONE_TOOLS.map((tool) => ({ keys: [tool.key.toUpperCase()], label: tool.label })),
			{ keys: ["Esc"], label: "Back to Select, or clear the selection" },
		],
	},
	{
		title: "Selection",
		items: [
			{ keys: ["Shift+Click", "Ctrl+Click"], label: "Add or remove an item" },
			{ keys: ["Drag"], label: "On empty space: select everything the box touches" },
			{ keys: ["Ctrl+A"], label: "Select all (except locked and hidden)" },
			{ keys: ["Arrows"], label: "Nudge 1 px" },
			{ keys: ["Shift+Arrows"], label: "Nudge 10 px" },
			{ keys: ["Shift+Drag"], label: "Move straight across or down" },
			{ keys: ["Ctrl+Drag"], label: "Move without snapping to guides" },
			{ keys: ["Alt+Drag"], label: "With a drawing tool: draw over an item instead of moving it" },
		],
	},
	{
		title: "Edit",
		items: [
			{ keys: ["Ctrl+Z"], label: "Undo" },
			{ keys: ["Ctrl+Shift+Z", "Ctrl+Y"], label: "Redo" },
			{ keys: ["Ctrl+C"], label: "Copy" },
			{ keys: ["Ctrl+V"], label: "Paste" },
			{ keys: ["Ctrl+D"], label: "Duplicate" },
			{ keys: ["Del"], label: "Delete" },
			{ keys: ["Ctrl+/"], label: "Lock or unlock in place" },
			{ keys: ["Ctrl+S"], label: "Save" },
		],
	},
	{
		title: "Arrange",
		items: [
			...ALIGN_COMMANDS.map((command) => ({ keys: [command.keys], label: command.label })),
			{ keys: ["Alt+Shift+H"], label: "Distribute horizontally" },
			{ keys: ["Alt+Shift+V"], label: "Distribute vertically" },
			{ keys: ["Alt+↑", "Alt+↓"], label: "Move up or down the Layers list (and the result columns)" },
		],
	},
	{
		title: "View",
		items: [
			{ keys: ["Ctrl+="], label: "Zoom in" },
			{ keys: ["Ctrl+-"], label: "Zoom out" },
			{ keys: ["Ctrl+0"], label: "Fit the sheet" },
			{ keys: ["Shift+0", "Ctrl+1"], label: "Actual size (100%)" },
			{ keys: ["Ctrl+Wheel"], label: "Zoom at the pointer" },
			{ keys: ["Wheel", "Space+Drag"], label: "Move around the sheet" },
			{ keys: ["?"], label: "This list" },
		],
	},
];

type History = { past: TemplateDocument[]; future: TemplateDocument[] };

export function DrawerEditor({ templateId }: { templateId: string | null }) {
	const [draft, setDraft] = useState<{ info: DraftInfo; align: AlignResult } | null>(null);
	if (!templateId && !draft) return <UploadStep onReady={(info, align) => setDraft({ info, align })} />;
	return <Editor templateId={templateId} draft={draft} />;
}

// ------------------------------------------------------------- upload step

function UploadStep({ onReady }: { onReady: (info: DraftInfo, align: AlignResult) => void }) {
	const [info, setInfo] = useState<DraftInfo | null>(null);
	const [page, setPage] = useState(0);
	const [mode, setMode] = useState<AlignMode>("markers");
	const [busy, setBusy] = useState<"upload" | "align" | null>(null);
	const [result, setResult] = useState<AlignResult | null>(null);
	const [error, setError] = useState<string | null>(null);
	const [dragging, setDragging] = useState(false);
	const fileRef = useRef<HTMLInputElement>(null);

	const upload = async (file: File | undefined) => {
		if (!file) return;
		setBusy("upload");
		setError(null);
		setResult(null);
		try {
			const response = await uploadDocument(file);
			setInfo(response);
			setPage(0);
			await align(response, 0, mode);
		} catch (uploadError) {
			setError(errorMessage(uploadError, "The file could not be opened."));
		} finally {
			setBusy(null);
		}
	};

	const align = async (target: DraftInfo, pageIndex: number, alignMode: AlignMode) => {
		setBusy("align");
		setError(null);
		try {
			const response = await alignDraft(target.draftId, { page: pageIndex, mode: alignMode });
			setResult(response);
			if (!response.found && response.message) setError(response.message);
		} catch (alignError) {
			setResult(null);
			setError(errorMessage(alignError, "The sheet could not be aligned."));
		} finally {
			setBusy(null);
		}
	};

	return (
		<div className="page">
			<div className="page-inner narrow">
				<div className="page-head">
					<div className="row" style={{ alignItems: "flex-start" }}>
						<IconButton label="Back to templates" onClick={() => navigate("templates")}>
							<CaretLeft size={16} />
						</IconButton>
						<div>
							<div className="page-title">
								<h1>Draw on a scanned template</h1>
								<GuideLink id="drawer-upload" title="Upload a scan or PDF" size="md" newTab />
							</div>
							<p className="lede">Upload a scan or photo of the answer sheet (blank or filled). CRATOR finds its alignment marks, then you draw boxes over the bubbles, barcodes and handwriting areas.</p>
						</div>
					</div>
				</div>
				<div
					className={`dropzone ${dragging ? "dragging" : ""}`}
					onDragOver={(event) => {
						event.preventDefault();
						setDragging(true);
					}}
					onDragLeave={() => setDragging(false)}
					onDrop={(event) => {
						event.preventDefault();
						setDragging(false);
						void upload(event.dataTransfer.files?.[0]);
					}}
				>
					<input ref={fileRef} type="file" hidden accept=".jpg,.jpeg,.png,.tif,.tiff,.bmp,.webp,.pdf" onChange={(event) => void upload(event.target.files?.[0])} />
					{busy === "upload" ? <Spinner size={22} /> : <UploadSimple size={26} />}
					<div className="col" style={{ gap: 2, alignItems: "center" }}>
						<strong>{info ? info.name : "Drop a sheet here"}</strong>
						<span className="small muted">JPG, PNG, TIFF, BMP, WEBP or PDF · scans at 150-300 dpi work best</span>
					</div>
					<Button onClick={() => fileRef.current?.click()} disabled={busy !== null}>
						{info ? "Choose another file" : "Choose file"}
					</Button>
				</div>
				{/* Upload errors before any file was accepted (damaged, too large, unsupported). */}
				{!info && error && <Notice tone="error">{error}</Notice>}

				{info && (
					<div className="panel">
						<div className="panel-header">
							<div className="panel-title">
								<h2>Alignment</h2>
								<p>How CRATOR lines up every scan with the template</p>
							</div>
							<Segmented
								value={mode}
								onChange={(next) => {
									setMode(next);
									void align(info, page, next);
								}}
								options={[
									{ value: "markers", label: "Corner markers" },
									{ value: "page+markers", label: "Photo with markers" },
									{ value: "page", label: "Page edges" },
									{ value: "none", label: "Already aligned" },
								]}
							/>
						</div>
						<div className="panel-body col gap-4">
							{/* Upload warnings: a sheet turned on its side, pages left out of a long file. */}
							{info.warnings?.map((warning) => (
								<Notice key={warning} tone="warning">
									{warning}
								</Notice>
							))}
							{info.pages.length > 1 && (
								<div className="row wrap">
									{info.pages.map((item) => (
										<button key={item.index} type="button" className="chip" aria-pressed={item.index === page} onClick={() => (setPage(item.index), void align(info, item.index, mode))}>
											Page {item.index + 1}
										</button>
									))}
								</div>
							)}
							<p className="small secondary-text">
								{mode === "markers"
									? "Best for flat scans of sheets with printed corner marks (squares, circles or targets), straight or rotated by a degree or two."
									: mode === "page+markers"
										? "For a phone photo of a sheet on a table: finds the paper first, then the corner marks inside it."
										: mode === "page"
										? "Uses the paper edge on a dark background. Good for photos of sheets without markers."
										: "Use when scans are already cropped exactly to the page by the scanner."}
							</p>
							{error && <Notice tone="warning">{error}</Notice>}
							{!error && result?.found && result.message && (
								<Notice tone="warning" title="Check this before drawing">
									{result.message}
								</Notice>
							)}
							<div className="align-preview">
								<figure>
									<img src={draftPageUrl(info.draftId, page, 700)} alt="Uploaded sheet" />
									<figcaption className="xsmall muted">Uploaded</figcaption>
								</figure>
								<figure>
									{busy === "align" ? (
										<div className="align-wait">
											<Spinner size={22} />
										</div>
									) : result?.found ? (
										<img src={draftReferenceUrl(info.draftId, result.version)} alt="Aligned sheet" />
									) : (
										<div className="align-wait">
											<Warning size={22} />
										</div>
									)}
									<figcaption className="xsmall muted">Aligned frame {result?.found ? `· ${result.pageDimensions[0]} × ${result.pageDimensions[1]} px` : ""}</figcaption>
								</figure>
							</div>
						</div>
						<div className="panel-footer">
							<Button variant="primary" onClick={() => result && onReady(info, result)} disabled={!result?.found || busy !== null}>
								Start drawing
							</Button>
						</div>
					</div>
				)}
			</div>
		</div>
	);
}

// ------------------------------------------------------------------ editor

function Editor({ templateId, draft }: { templateId: string | null; draft: { info: DraftInfo; align: AlignResult } | null }) {
	const { toast, ai } = useApp();
	const confirm = useConfirm();
	const [document, setDocumentState] = useState<TemplateDocument | null>(null);
	const docRef = useRef<TemplateDocument | null>(null);
	const setDocument = useCallback((next: TemplateDocument) => {
		docRef.current = next;
		setDocumentState(next);
	}, []);
	const [history, setHistoryState] = useState<History>({ past: [], future: [] });
	const historyRef = useRef(history);
	const setHistory = useCallback((next: History) => {
		historyRef.current = next;
		setHistoryState(next);
	}, []);
	const lastCommit = useRef<{ key: string | null; time: number }>({ key: null, time: 0 });
	const [image, setImage] = useState<{ url: string; rect: Rect | null } | null>(null);
	// Another sheet under a saved template, shown until Save keeps it (owner, 10 November 2026: "an option to
	// change the reference sheet for a template"). ``savedImage``: the saved picture, for Put back.
	const [newSheet, setNewSheetState] = useState<SheetChange | null>(null);
	const newSheetRef = useRef<SheetChange | null>(null);
	const setNewSheet = useCallback((next: SheetChange | null) => {
		newSheetRef.current = next;
		setNewSheetState(next);
	}, []);
	const savedImage = useRef<{ url: string; rect: Rect | null } | null>(null);
	const [sheetBusy, setSheetBusy] = useState(false);
	const sheetInput = useRef<HTMLInputElement>(null);
	const [selection, setSelection] = useState<ItemRef[]>([]);
	const [hidden, setHidden] = useState<Set<string>>(() => new Set());
	const [hoverKey, setHoverKey] = useState<string | null>(null);
	const [tool, setTool] = useState<ToolKind>("select");
	// A value's own box being drawn inside a handwriting box that holds several values (the side panel's
	// Draw its box; owner, 8 November 2026). It lasts while the handwriting tool is on for it.
	const [valueBox, setValueBox] = useState<{ zoneId: string; index: number } | null>(null);
	const [busyRect, setBusyRect] = useState<Rect | null>(null);
	// The template as last saved (null for a new drawing): "Unsaved" means the
	// document differs from it, so undoing back to the saved state is "Saved" again.
	const [savedJson, setSavedJson] = useState<string | null>(null);
	const dirty = useMemo(
		() => Boolean(document) && (savedJson === null || JSON.stringify(document) !== savedJson || newSheet !== null),
		[document, savedJson, newSheet],
	);
	const [saving, setSaving] = useState(false);
	const [validation, setValidation] = useState<{ ok: boolean; error?: string; columns?: string[]; questions?: number } | null>(null);
	const [symbologies, setSymbologies] = useState<Record<string, string>>({ any: "Any common barcode" });
	// How new handwriting zones are read, and what Use defaults puts back: the offline
	// reader (free, on this computer). Only a computer without it (an incomplete
	// installation) that has AI set up starts new zones on AI.
	const [offlineReader, setOfflineReader] = useState(true);
	const handwritingEngine: "local" | "gemini" = !offlineReader && ai.configured ? "gemini" : "local";
	const [loadError, setLoadError] = useState<string | null>(null);
	const [testOpen, setTestOpen] = useState(false);
	const [shortcutsOpen, setShortcutsOpen] = useState(false);
	const [detecting, setDetecting] = useState(false);
	const [redetecting, setRedetecting] = useState(false);
	const [snapping, setSnapping] = useState(false);
	const [readOnly, setReadOnly] = useState(false);
	const readOnlyRef = useRef(false);
	readOnlyRef.current = readOnly;
	const [zoom, setZoom] = useState(0.5);
	const [cursor, setCursor] = useState<[number, number] | null>(null);
	const [railExpanded, setRailExpanded] = useStoredState("crator-drawer-rail-expanded", true);
	const [snapOn, setSnapOn] = useStoredState("crator-drawer-snap", true);
	const [sizeLinked, setSizeLinked] = useStoredState("crator-drawer-link-size", true);
	const canvas = useRef<CanvasApi>(null);
	const dragStart = useRef<TemplateDocument | null>(null);
	// ``pastes``: how often this copy was pasted, so each paste lands further along.
	const clipboard = useRef<{ fields: BubbleField[]; zones: Zone[]; pastes: number }>({ fields: [], zones: [], pastes: 0 });
	const anchor = useRef<ItemRef | null>(null);
	const source = useMemo(() => ({ templateId, draftId: draft?.info.draftId ?? null }), [templateId, draft]);
	// The revision of the template as this tab read or last saved it: a save says it, so a template saved elsewhere
	// meanwhile (another tab, the Results screen's Column order) is never written over (owner, 14 November 2026).
	const baseRevision = useRef<string | null>(null);
	// And of its sheet's pictures: a new sheet saved elsewhere may leave the file as it was (templateMerge.ts).
	const basePicture = useRef<string | null | undefined>(undefined);
	const dirtyRef = useRef(false);
	dirtyRef.current = dirty;
	const savedJsonRef = useRef<string | null>(null);
	savedJsonRef.current = savedJson;

	/** The template as saved, shown with its picture (on opening, and when this tab takes the saved one again). */
	const showSaved = useCallback(
		async (id: string, response: Loaded, alive: () => boolean = () => true) => {
			setDocument(response.document);
			setSavedJson(JSON.stringify(response.document));
			baseRevision.current = response.summary.revision ?? null;
			basePicture.current = response.summary.pictureRevision;
			setReadOnly(response.summary.builtin);
			const frameUrl = response.summary.hasReference ? referenceUrl(id, response.summary.updated) : null;
			const full = response.document.crator.referenceFull;
			if (full?.rect) {
				const fullUrl = templateReferenceFullUrl(id, response.summary.updated);
				const ok = await imageLoads(fullUrl);
				if (!alive()) return;
				if (ok) {
					setImage({ url: fullUrl, rect: full.rect });
					return;
				}
			}
			setImage(frameUrl ? { url: frameUrl, rect: null } : null);
		},
		[setDocument],
	);

	useEffect(() => {
		let cancelled = false;
		getMeta()
			.then((meta) => !cancelled && setSymbologies(meta.symbologies))
			.catch(() => void 0);
		getDrawerCapabilities()
			.then((capabilities) => !cancelled && setOfflineReader(capabilities.offlineHandwriting !== false))
			.catch(() => void 0);
		if (templateId) {
			setNewSheet(null);
			savedImage.current = null;
			getTemplate(templateId)
				.then((response) => {
					if (!cancelled) void showSaved(templateId, response, () => !cancelled);
				})
				.catch((error) => !cancelled && setLoadError(errorMessage(error)));
		} else if (draft) {
			const blank = blankDocument(draft.align.pageDimensions, { markerRatio: draft.align.markerRatio, processing: draft.align.processing, name: draft.info.name.replace(/\.[^.]+$/, "") });
			if (draft.align.preProcessors) blank.preProcessors = draft.align.preProcessors;
			setDocument(blank);
			const rect = draft.align.referenceRect ?? null;
			setImage(rect ? { url: draftReferenceFullUrl(draft.info.draftId, draft.align.version), rect } : { url: draftReferenceUrl(draft.info.draftId, draft.align.version), rect: null });
		}
		return () => {
			cancelled = true;
		};
	}, [templateId, draft, setDocument, setNewSheet, showSaved]);

	// Live validation (debounced).
	useEffect(() => {
		if (!document) return;
		const timer = window.setTimeout(() => {
			validateTemplate(document)
				.then(setValidation)
				.catch(() => void 0);
		}, 350);
		return () => window.clearTimeout(timer);
	}, [document]);

	const { leave: leaveTo, allowNext } = useLeaveGuard(dirty, "Leave without saving?", "Your changes to this template will be lost.");

	// ------------------------------------------------------------- history

	/** Two items that must not overlap would (``newOverlap``): say so; the change is not made. */
	const refuseOverlap = useCallback(
		(names: [string, string]) =>
			toast("info", "Items cannot overlap", `“${names[0]}” would overlap “${names[1]}”. Only image crops and handwriting boxes may overlap other items.`),
		[toast],
	);

	/** Apply a change as one undo step. ``guard``: refuse it (false) when it makes two items overlap. */
	const commit = useCallback(
		(next: TemplateDocument, options: { coalesce?: string; guard?: boolean } = {}): boolean => {
			if (readOnlyRef.current) return false; // built-ins are read-only: no edits, no "unsaved" state
			const before = docRef.current;
			if (!before || sameDocument(next, before)) return false; // one undo step per real change
			const clash = options.guard ? newOverlap(before.crator, next.crator) : null;
			if (clash) {
				refuseOverlap(clash);
				return false;
			}
			const now = Date.now();
			// A run of edits to one control (typing a name) is one undo step.
			const merge = Boolean(options.coalesce) && lastCommit.current.key === options.coalesce && now - lastCommit.current.time < 1500;
			const current = historyRef.current;
			setHistory(merge ? { past: current.past, future: [] } : { past: [...current.past.slice(-100), before], future: [] });
			lastCommit.current = { key: options.coalesce ?? null, time: now };
			setDocument(next);
			return true;
		},
		[setDocument, setHistory, refuseOverlap],
	);

	const update = useCallback(
		(mutator: (meta: TemplateDocument["crator"]) => TemplateDocument["crator"], options: { coalesce?: string; guard?: boolean } = {}): boolean => {
			const current = docRef.current;
			if (!current || readOnlyRef.current) return false;
			// A column renamed in the panel keeps its place and title in the order saved for the template.
			const next = mutator(current.crator);
			return commit({ ...current, crator: withRenamedColumns(next, renamedColumns(current.crator, next)) }, options);
		},
		[commit],
	);

	const undo = useCallback(() => {
		const { past, future } = historyRef.current;
		const current = docRef.current;
		if (!past.length || !current) return;
		setHistory({ past: past.slice(0, -1), future: [current, ...future] });
		lastCommit.current = { key: null, time: 0 };
		setDocument(past[past.length - 1]);
	}, [setDocument, setHistory]);

	const redo = useCallback(() => {
		const { past, future } = historyRef.current;
		const current = docRef.current;
		if (!future.length || !current) return;
		setHistory({ past: [...past, current], future: future.slice(1) });
		lastCommit.current = { key: null, time: 0 };
		setDocument(future[0]);
	}, [setDocument, setHistory]);

	// ------------------------------------------------------------- derived

	const page = (document?.pageDimensions ?? [1240, 1754]) as [number, number];
	const fields = document?.crator.fields ?? [];
	const zones = document?.crator.zones ?? [];
	const limits = useMemo(() => zoneLimits(page, image?.rect ?? null), [page, image?.rect]);
	const fieldById = useMemo(() => new Map(fields.map((item) => [item.id, item])), [fields]);
	const zoneById = useMemo(() => new Map(zones.map((item) => [item.id, item])), [zones]);
	const itemOf = useCallback((ref: ItemRef): BubbleField | Zone | undefined => (ref.type === "field" ? fieldById.get(ref.id) : zoneById.get(ref.id)), [fieldById, zoneById]);
	const boundsOf = useCallback((ref: ItemRef): Rect | null => {
		if (ref.type === "field") {
			const field = fieldById.get(ref.id);
			return field ? fieldBounds(field) : null;
		}
		return zoneById.get(ref.id)?.rect ?? null;
	}, [fieldById, zoneById]);
	const isLocked = useCallback((ref: ItemRef) => Boolean(itemOf(ref)?.locked), [itemOf]);
	const selected = useMemo(() => selection.filter((ref) => itemOf(ref)), [selection, itemOf]);
	const movable = useMemo(() => selected.filter((ref) => !isLocked(ref)), [selected, isLocked]);
	const singleField = selected.length === 1 && selected[0].type === "field" ? fieldById.get(selected[0].id) ?? null : null;
	const singleZone = selected.length === 1 && selected[0].type === "zone" ? zoneById.get(selected[0].id) ?? null : null;
	const valueBoxZone = valueBox ? zoneById.get(valueBox.zoneId) ?? null : null;
	// Another tool, another selection, or the value gone: no value box is being drawn any more.
	useEffect(() => {
		if (!valueBox) return;
		// A correction window's print box (ADR-064) is drawn with its own tool, a value's box with the handwriting tool.
		const window = valueBoxZone?.kind === "correction";
		const gone = window ? !valueBoxZone?.printBoxes?.[valueBox.index] : !valueBoxZone?.outputs?.[valueBox.index] || (valueBoxZone.outputs?.length ?? 0) < 2;
		if (tool !== (window ? "correction" : "handwriting") || singleZone?.id !== valueBox.zoneId || gone) setValueBox(null);
	}, [valueBox, tool, singleZone?.id, valueBoxZone]);

	// Undo or delete can remove selected items: keep the selection to what exists.
	useEffect(() => {
		if (selected.length !== selection.length) setSelection(selected);
	}, [selected, selection.length]);

	// The layers list follows a selection made on the page.
	const lastSelectedKey = selected.length ? refKey(selected[selected.length - 1]) : null;
	useEffect(() => scrollLayerIntoView(lastSelectedKey), [lastSelectedKey]);

	// ------------------------------------------------------------- geometry edits

	/** Move items by (dx, dy) as one group, kept inside the frame (fields) or the zone area. */
	const translate = useCallback(
		(base: TemplateDocument, refs: ItemRef[], dx: number, dy: number): TemplateDocument => {
			const keys = new Set(refs.map(refKey));
			let minX = -Infinity;
			let maxX = Infinity;
			let minY = -Infinity;
			let maxY = Infinity;
			const bound = (rect: Rect, area: Rect) => {
				minX = Math.max(minX, area[0] - rect[0]);
				maxX = Math.min(maxX, area[0] + area[2] - (rect[0] + rect[2]) - 1);
				minY = Math.max(minY, area[1] - rect[1]);
				maxY = Math.min(maxY, area[1] + area[3] - (rect[1] + rect[3]) - 1);
			};
			const frame: Rect = [0, 0, base.pageDimensions[0], base.pageDimensions[1]];
			for (const field of base.crator.fields) if (keys.has(`field:${field.id}`)) bound(fieldBounds(field), frame);
			for (const zone of base.crator.zones) if (keys.has(`zone:${zone.id}`)) bound(zone.rect, limits);
			const clampAxis = (value: number, low: number, high: number) => (low > high ? 0 : Math.round(Math.min(high, Math.max(low, value))));
			const ox = clampAxis(dx, minX, maxX);
			const oy = clampAxis(dy, minY, maxY);
			if (!ox && !oy) return base;
			return {
				...base,
				crator: {
					...base.crator,
					fields: base.crator.fields.map((field) => (keys.has(`field:${field.id}`) ? { ...field, origin: [field.origin[0] + ox, field.origin[1] + oy] as [number, number] } : field)),
					zones: base.crator.zones.map((zone) => (keys.has(`zone:${zone.id}`) ? { ...zone, rect: [zone.rect[0] + ox, zone.rect[1] + oy, zone.rect[2], zone.rect[3]] as Zone["rect"], ...movedValueBoxes(zone, ox, oy) } : zone)),
				},
			};
		},
		[limits],
	);

	const reshape = useCallback(
		(base: TemplateDocument, ref: ItemRef, rect: Rect): TemplateDocument => {
			if (ref.type === "field") return { ...base, crator: { ...base.crator, fields: base.crator.fields.map((field) => (field.id === ref.id ? fitFieldToRect(field, clampRect(rect, page)) : field)) } };
			return { ...base, crator: { ...base.crator, zones: base.crator.zones.map((zone) => (zone.id === ref.id ? { ...zone, rect: aroundValueBoxes(zone, clampInto(rect, limits)) } : zone)) } };
		},
		[page, limits],
	);

	/** End of a drag: the pre-drag state is the undo point; auto-named zones follow their new position.
	 *  A move or resize that leaves two items overlapping goes back to where it started. */
	const finishDrag = useCallback(() => {
		const before = dragStart.current;
		dragStart.current = null;
		const current = docRef.current;
		if (!before || !current) return;
		const clash = newOverlap(before.crator, current.crator);
		if (clash) {
			setDocument(before);
			refuseOverlap(clash);
			return;
		}
		const renamed = { ...current, crator: { ...current.crator, zones: renameAutoZones(current.crator.zones) } };
		setDocument(renamed);
		if (sameDocument(renamed, before)) return; // a click on a handle, a nudge against the page edge
		const h = historyRef.current;
		setHistory({ past: [...h.past.slice(-100), before], future: [] });
		lastCommit.current = { key: null, time: 0 };
	}, [setDocument, setHistory, refuseOverlap]);

	const onMove = useCallback(
		(refs: ItemRef[], dx: number, dy: number, done: boolean) => {
			if (readOnlyRef.current) return;
			if (done) return finishDrag();
			const base = dragStart.current ?? (dragStart.current = docRef.current);
			if (base) setDocument(translate(base, refs, dx, dy));
		},
		[finishDrag, setDocument, translate],
	);

	const onResize = useCallback(
		(ref: ItemRef, rect: Rect, done: boolean) => {
			if (readOnlyRef.current) return;
			if (done) return finishDrag();
			const base = dragStart.current ?? (dragStart.current = docRef.current);
			if (base) setDocument(reshape(base, ref, rect));
		},
		[finishDrag, reshape, setDocument],
	);

	const nudge = (dx: number, dy: number) => {
		const current = docRef.current;
		if (!current || !movable.length) return;
		commit(translate(current, movable, dx, dy), { coalesce: `nudge:${movable.map(refKey).join(",")}`, guard: true });
	};

	const arrange = (edge: AlignEdge) => {
		const current = docRef.current;
		if (!current || movable.length < 2) return;
		const rects = movable.map((ref) => boundsOf(ref)!);
		const group = unionBox(rects)!;
		let next = current;
		movable.forEach((ref, index) => {
			const rect = rects[index];
			let dx = 0;
			let dy = 0;
			if (edge === "left") dx = group[0] - rect[0];
			if (edge === "right") dx = group[0] + group[2] - (rect[0] + rect[2]);
			if (edge === "center") dx = group[0] + group[2] / 2 - (rect[0] + rect[2] / 2);
			if (edge === "top") dy = group[1] - rect[1];
			if (edge === "bottom") dy = group[1] + group[3] - (rect[1] + rect[3]);
			if (edge === "middle") dy = group[1] + group[3] / 2 - (rect[1] + rect[3] / 2);
			if (dx || dy) next = translate(next, [ref], dx, dy);
		});
		commit({ ...next, crator: { ...next.crator, zones: renameAutoZones(next.crator.zones) } }, { guard: true });
	};

	const distribute = (axis: "x" | "y") => {
		const current = docRef.current;
		if (!current || movable.length < 3) return;
		const i = axis === "x" ? 0 : 1;
		const entries = movable.map((ref) => [ref, boundsOf(ref)!] as const).sort((a, b) => a[1][i] - b[1][i]);
		const first = entries[0][1];
		const last = entries[entries.length - 1][1];
		const total = entries.reduce((sum, [, rect]) => sum + rect[i + 2], 0);
		const gap = (last[i] + last[i + 2] - first[i] - total) / (entries.length - 1);
		let cursorAt = first[i];
		let next = current;
		for (const [ref, rect] of entries) {
			const delta = cursorAt - rect[i];
			if (Math.round(delta)) next = translate(next, [ref], axis === "x" ? delta : 0, axis === "y" ? delta : 0);
			cursorAt += rect[i + 2] + gap;
		}
		commit({ ...next, crator: { ...next.crator, zones: renameAutoZones(next.crator.zones) } }, { guard: true });
	};

	const matchSize = (dimension: "width" | "height") => {
		const current = docRef.current;
		if (!current || movable.length < 2) return;
		const reference = boundsOf(movable[0])!;
		let next = current;
		for (const ref of movable.slice(1)) {
			const rect = boundsOf(ref)!;
			const target: Rect = dimension === "width" ? [rect[0], rect[1], reference[2], rect[3]] : [rect[0], rect[1], rect[2], reference[3]];
			next = reshape(next, ref, target);
		}
		commit(next, { guard: true });
	};

	const setLocked = (refs: ItemRef[], locked: boolean) => {
		const keys = new Set(refs.map(refKey));
		const apply = <T extends { id: string; locked?: boolean }>(item: T, type: string): T => {
			if (!keys.has(`${type}:${item.id}`)) return item;
			const next = { ...item };
			if (locked) next.locked = true;
			else delete next.locked;
			return next;
		};
		update((meta) => ({ ...meta, fields: meta.fields.map((field) => apply(field, "field")), zones: meta.zones.map((zone) => apply(zone, "zone")) }));
	};

	const toggleLock = (refs: ItemRef[] = selected) => {
		if (!refs.length) return;
		const lock = refs.some((ref) => !isLocked(ref));
		setLocked(refs, lock);
		toast("info", lock ? `Locked ${refs.length === 1 ? "in place" : `${refs.length} items`}` : `Unlocked ${refs.length === 1 ? "" : `${refs.length} items`}`.trim(), lock ? "Clicks on the page now pass through to the items beneath. Unlock from the layers list or press Ctrl+/." : undefined);
	};

	const toggleHidden = (refs: ItemRef[]) => {
		if (!refs.length) return;
		setHidden((current) => {
			const next = new Set(current);
			const hide = refs.some((ref) => !current.has(refKey(ref)));
			for (const ref of refs) {
				if (hide) next.add(refKey(ref));
				else next.delete(refKey(ref));
			}
			return next;
		});
	};

	const removeItems = (refs: ItemRef[]) => {
		const deletable = refs.filter((ref) => !isLocked(ref));
		const kept = refs.length - deletable.length;
		if (!deletable.length) {
			toast("info", refs.length === 1 ? "This item is locked" : "These items are locked", "Unlock first to delete (Ctrl+/).");
			return;
		}
		const keys = new Set(deletable.map(refKey));
		update((meta) => ({ ...meta, fields: meta.fields.filter((item) => !keys.has(`field:${item.id}`)), zones: renameAutoZones(meta.zones.filter((item) => !keys.has(`zone:${item.id}`))) }));
		setSelection((current) => current.filter((ref) => !keys.has(refKey(ref))));
		if (kept) toast("info", `${kept} locked item${kept === 1 ? " was" : "s were"} kept`, "Unlock to delete.");
	};

	/**
	 * Copies of fields and zones beside the originals, with fresh ids, unique names and
	 * continued question numbers. ``step`` 2, 3 … puts repeated pastes further along.
	 */
	const cloneItems = (sourceFields: BubbleField[], sourceZones: Zone[], step = 1) => {
		const current = docRef.current;
		if (!current || readOnlyRef.current || (!sourceFields.length && !sourceZones.length)) return;
		const fieldBox = unionBox(sourceFields.map((field) => fieldBounds(field)));
		const zoneBox = unionBox(sourceZones.map((zone) => zone.rect));
		const group = unionBox([fieldBox, zoneBox].filter((box): box is Rect => Boolean(box)))!;
		const [pw, ph] = current.pageDimensions;
		// Bubble blocks stay inside the marker frame; zones too unless they already lie
		// outside it, then inside the area of the scan shown around it.
		const inside = (box: Rect | null, area: Rect, dx: number, dy: number) =>
			!box || (box[0] + dx >= area[0] && box[1] + dy >= area[1] && box[0] + box[2] + dx < area[0] + area[2] && box[1] + box[3] + dy < area[1] + area[3]);
		const frame: Rect = [0, 0, pw, ph];
		const zoneArea = inside(zoneBox, frame, 0, 0) ? frame : limits;
		const fits = ([dx, dy]: [number, number]) => inside(fieldBox, frame, dx, dy) && inside(zoneBox, zoneArea, dx, dy);
		const beside: [number, number] = [group[2] + 20, 0];
		const below: [number, number] = [0, group[3] + 20];
		const first: [number, number] = fits(beside) ? beside : fits(below) ? below : [20, 20];
		const further: [number, number] = [first[0] * step, first[1] * step];
		const diagonal: [number, number] = [20 * step, 20 * step];
		const offset = fits(further) ? further : fits(diagonal) ? diagonal : first;
		const taken = new Set([...current.crator.fields.map((item) => item.name.toLowerCase()), ...current.crator.zones.map((item) => item.name.toLowerCase())]);
		const unique = (base: string) => {
			let name = base;
			let counter = 2;
			while (taken.has(name.toLowerCase())) name = `${base} ${counter++}`;
			taken.add(name.toLowerCase());
			return name;
		};
		const usedLabels = new Set(current.crator.fields.filter((item) => !item.join && Array.isArray(item.labels)).flatMap((item) => item.labels as string[]));
		let nextQ = nextQuestionNumber(current.crator.fields);
		const newFields: BubbleField[] = sourceFields.map((original) => {
			const copy: BubbleField = JSON.parse(JSON.stringify(original));
			copy.id = newId("f");
			delete copy.locked;
			const [x, y, w, h] = fieldBounds(copy);
			const [cx, cy] = clampRect([x + offset[0], y + offset[1], w, h], current.pageDimensions);
			copy.origin = [cx, cy];
			if (copy.join) {
				copy.name = unique(original.name.replace(/ copy( \d+)?$/, "") + " copy");
				copy.join = { ...copy.join, column: copy.name };
			} else if (!Array.isArray(copy.labels) && copy.role === "question") {
				const count = fieldCount(copy);
				copy.labels = { ...(copy.labels ?? { prefix: "Q", start: 1 }), start: nextQ };
				copy.name = unique(count > 1 ? `Questions ${nextQ}-${nextQ + count - 1}` : `Question ${nextQ}`);
				nextQ += count;
			} else {
				copy.name = unique(original.name.replace(/ copy( \d+)?$/, "") + " copy");
				if (Array.isArray(copy.labels)) {
					copy.labels = copy.labels.map((label) => {
						let fresh = `${label}_2`;
						let counter = 3;
						while (usedLabels.has(fresh)) fresh = `${label}_${counter++}`;
						usedLabels.add(fresh);
						return fresh;
					});
				}
			}
			return copy;
		});
		const newZones: Zone[] = sourceZones.map((original) => {
			const copy: Zone & { autoName?: boolean } = JSON.parse(JSON.stringify(original));
			copy.id = newId("z");
			delete copy.locked;
			delete copy.value;
			copy.rect = clampInto([original.rect[0] + offset[0], original.rect[1] + offset[1], original.rect[2], original.rect[3]], limits);
			Object.assign(copy, movedValueBoxes(original, copy.rect[0] - original.rect[0], copy.rect[1] - original.rect[1]));
			if (!(original as Zone & { autoName?: boolean }).autoName) {
				copy.name = unique(`${original.name}_copy`);
				if (copy.kind === "handwriting" && (copy.outputs?.length ?? 0) <= 1) copy.outputs = [{ name: copy.name, hint: copy.outputs?.[0]?.hint ?? "" }];
			}
			return copy;
		});
		commit({ ...current, crator: { ...current.crator, fields: [...current.crator.fields, ...newFields], zones: renameAutoZones([...current.crator.zones, ...newZones]) } });
		setSelection([...newFields.map((field) => ({ type: "field" as const, id: field.id })), ...newZones.map((zone) => ({ type: "zone" as const, id: zone.id }))]);
	};

	const duplicateItems = (refs: ItemRef[] = selected) => {
		cloneItems(
			refs.filter((ref) => ref.type === "field").map((ref) => fieldById.get(ref.id)!).filter(Boolean),
			refs.filter((ref) => ref.type === "zone").map((ref) => zoneById.get(ref.id)!).filter(Boolean),
		);
	};

	// ------------------------------------------------------------- add items

	/** Add a drawn bubble block (false when it would overlap another item). */
	const addFieldFromProposal = (proposal: Proposal | null, kind: FieldKind, rect: Rect): boolean => {
		const defaults = kindDefaults(kind);
		const start = nextQuestionNumber(fields);
		let field: BubbleField;
		if (proposal) {
			field = { ...(proposal as BubbleField), id: newId("f"), kind };
			delete (field as Proposal).confidence;
			delete (field as Proposal).detected;
		} else {
			const [rows, cols] = DEFAULT_GRID[kind];
			const bubble = Math.max(12, Math.round(Math.min(rect[2] / (cols * 1.5), rect[3] / (rows * 1.4))));
			field = fitFieldToRect(
				{ id: newId("f"), kind, name: DEFAULT_NAMES[kind], origin: [rect[0], rect[1]], bubble: [bubble, bubble], rows, cols, rowGap: bubble * 1.4, colGap: bubble * 1.5, axis: defaults.axis ?? "rows", values: defaults.values as string[], role: defaults.role, multi: defaults.multi ?? false, join: defaults.join ?? null },
				[rect[0], rect[1], rect[2], rect[3]],
			);
		}
		const options = field.axis === "rows" ? field.cols : field.rows;
		const presetValues = defaults.values as string[] | undefined;
		if (presetValues && (!field.values?.length || (!Array.isArray(field.values[0]) && field.values.length !== options))) {
			field.values = presetValues.length >= options ? presetValues.slice(0, options) : Array.from({ length: options }, (_, index) => presetValues[index] ?? String(index + 1));
		}
		field.role = field.role ?? defaults.role;
		if (defaults.join !== undefined) field.join = defaults.join ? { column: DEFAULT_NAMES[kind], ...defaults.join } : null;
		if (!field.join) {
			if (field.role === "question") {
				const count = field.axis === "rows" ? field.rows : field.cols;
				field.labels = { prefix: "Q", start, step: 1, pad: 0 };
				field.name = count > 1 ? `Questions ${start}-${start + count - 1}` : `Question ${start}`;
			} else {
				// One column per answer: "Choice" for one, "Choice_1", "Choice_2" … for several.
				field.name = DEFAULT_NAMES[kind];
				field.labels = answerLabels(field.name, fieldCount(field));
			}
		} else {
			field.name = DEFAULT_NAMES[kind];
		}
		// Unique against the template as it is now (the bubble detection took a moment).
		if (!update((meta) => ({ ...meta, fields: [...meta.fields, withUniqueName(field, usedNames(meta.fields, meta.zones), usedColumns(meta.fields, meta.zones))] }), { guard: true })) return false;
		setSelection([{ type: "field", id: field.id }]);
		return true;
	};

	const onDraw = async (rawRect: Rect) => {
		if (!document || readOnly) return;
		if (valueBox) {
			// A value's own box: kept inside its handwriting box (AI reads the whole box, the offline reader this part).
			const zone = zoneById.get(valueBox.zoneId);
			const index = valueBox.index;
			setValueBox(null);
			setTool("select");
			if (zone?.kind === "correction") {
				// A correction window's print box (ADR-064): kept inside the window.
				const box = zone.printBoxes?.[index];
				const inside = box ? intersectRect(rawRect, zone.rect) : null;
				if (!box) return;
				if (!inside || inside[2] < 4 || inside[3] < 4) {
					toast("info", "Draw the print box inside its correction window", `Drag over the part of “${zone.name}” where ${box.name} is printed.`);
					return;
				}
				const rect = inside.map((value) => Math.round(value)) as Zone["rect"];
				update((meta) => ({ ...meta, zones: meta.zones.map((item) => (item.id === zone.id ? { ...item, printBoxes: (item.printBoxes ?? []).map((printBox, i) => (i === index ? { ...printBox, rect } : printBox)) } : item)) }), { guard: true });
				setSelection([{ type: "zone", id: zone.id }]);
				return;
			}
			if (!zone || !zone.outputs?.[index]) return;
			const inside = intersectRect(rawRect, zone.rect);
			if (!inside || inside[2] < 4 || inside[3] < 4) {
				toast("info", "Draw the value's box inside its handwriting box", `Drag over the part of “${zone.name}” where ${zone.outputs[index].name} is written.`);
				return;
			}
			const rect = inside.map((value) => Math.round(value)) as Zone["rect"];
			update((meta) => ({ ...meta, zones: meta.zones.map((item) => (item.id === zone.id ? { ...item, outputs: (item.outputs ?? []).map((output, i) => (i === index ? { ...output, rect } : output)) } : item)) }), { guard: true });
			setSelection([{ type: "zone", id: zone.id }]);
			return;
		}
		if ((FIELD_TOOLS as Array<{ kind: string }>).some((item) => item.kind === tool)) {
			const kind = tool as FieldKind;
			// Bubble blocks are read in the marker frame; most of the box must be inside it.
			if (overlapShare(rawRect, [0, 0, page[0], page[1]]) < 0.5) {
				toast("info", "Bubble blocks go inside the marker frame", "Draw them within the dashed outline. Barcodes, ICR boxes and handwriting may sit outside it.");
				return;
			}
			const rect = clampRect(rawRect, page);
			setBusyRect(rect);
			try {
				const proposal = await proposeField({ ...source, rect, kind, startLabel: nextQuestionNumber(fields) });
				if (addFieldFromProposal(proposal, kind, rect) && proposal.confidence !== undefined && proposal.confidence < 0.5) toast("info", "Check this block", "Bubble detection was unsure. Adjust rows, columns or spacing if the circles do not line up.");
			} catch {
				if (addFieldFromProposal(null, kind, rect)) toast("info", "Bubbles not detected", "A default grid was placed. Set rows, columns and spacing so the circles line up with the sheet.");
			} finally {
				setBusyRect(null);
			}
			return;
		}
		const kind = tool as ZoneKind;
		const rect = clampInto(rawRect, limits);
		const zone: Zone & { autoName?: boolean } = {
			id: newId("z"),
			kind,
			name: kind,
			rect,
			autoName: true,
			...(kind === "icr" ? { boxes: 10, charset: "digits" } : {}),
			// Read as Use defaults sets it (offline when this computer has the reader).
			...(kind === "handwriting" ? { ...zoneDefaultsPatch({ id: "", kind, name: kind, rect }, handwritingEngine), outputs: [] } : {}),
			...(kind === "barcode" ? { symbology: "any" } : {}),
			...(kind === "correction" ? { printBoxes: [], ai: true } : {}), // a new window is checked with AI (ADR-066)
		};
		if (!update((meta) => ({ ...meta, zones: renameAutoZones([...meta.zones, zone]) }), { guard: true })) return;
		setSelection([{ type: "zone", id: zone.id }]);
		if (kind === "barcode" || kind === "qr" || kind === "icr") {
			setSnapping(true);
			setBusyRect(rect);
			try {
				const snapped = await snapZone({ ...source, rect, kind });
				// The snap result belongs to the zone just drawn; merge it into the drawing step.
				const current = docRef.current;
				if (current) {
					// The snap is kept only when its outline overlaps nothing it must not; else the zone stays as drawn.
					const snappedZones = renameAutoZones(current.crator.zones.map((item) => (item.id === zone.id ? { ...item, rect: snapped.rect ?? item.rect, ...(snapped.value ? { value: snapped.value } : {}), ...(snapped.boxes ? { boxes: snapped.boxes } : {}) } : item)));
					if (!newOverlap(current.crator, { ...current.crator, zones: snappedZones })) setDocument({ ...current, crator: { ...current.crator, zones: snappedZones } });
				}
				if (kind !== "icr" && !snapped.value) toast("info", "No code read here yet", "That is fine for blank sheets. On filled sheets the code is read from each scan.");
			} catch {
				/* snapping is a convenience */
			} finally {
				setSnapping(false);
				setBusyRect(null);
			}
		}
	};

	// ------------------------------------------------------------- inspector actions

	const changeField = (patch: Partial<BubbleField>, coalesce?: string) => {
		if (!singleField) return;
		const id = singleField.id;
		update((meta) => ({ ...meta, fields: meta.fields.map((field) => (field.id === id ? { ...field, ...patch } : field)) }), { coalesce: coalesce ? `field:${id}:${coalesce}` : undefined, guard: true });
	};
	/** A typed field name: column names made from the old name follow it, clear of every other output column. */
	const renameField = (name: string) => {
		if (!singleField) return;
		const id = singleField.id;
		update(
			(meta) => {
				const taken = usedColumns(meta.fields.filter((field) => field.id !== id), meta.zones);
				return { ...meta, fields: meta.fields.map((field) => (field.id === id ? { ...field, ...renamePatch(field, name, taken) } : field)) };
			},
			{ coalesce: `field:${id}:name` },
		);
	};
	const changeZone = (patch: Partial<Zone> & { autoName?: boolean }, coalesce?: string) => {
		if (!singleZone) return;
		const id = singleZone.id;
		const before = singleZone.kind === "correction" ? windowValueColumns(singleZone) : [];
		update((meta) => {
			const next = { ...meta, zones: renameAutoZones(meta.zones.map((zone) => (zone.id === id ? withZonePatch(zone, patch) : zone))) };
			const changed = next.zones.find((zone) => zone.id === id);
			// A print box that now names a corrected-value column (ADR-068): the column goes right after Correction.
			const added = changed?.kind === "correction" ? windowValueColumns(changed).filter((column) => !before.includes(column)) : [];
			if (!added.length) return next;
			const keys = hasCheckColumn.includes("check") ? hasCheckColumn : [...hasCheckColumn, "check"];
			return { ...next, resultLayout: withColumnsAfterCorrection(meta.resultLayout, columnEntries.map((entry) => entry.column), added, keys) };
		}, { coalesce: coalesce ? `zone:${id}:${coalesce}` : undefined, guard: true });
	};

	const redetect = async () => {
		if (!singleField) return;
		setRedetecting(true);
		const [x, y, w, h] = fieldBounds(singleField);
		const pad = Math.max(singleField.bubble[0], 12);
		try {
			const proposal = await proposeField({ ...source, rect: clampRect([x - pad, y - pad, w + pad * 2, h + pad * 2], page), kind: singleField.kind });
			// The block moves onto the printed bubbles (their centres and spacing) but keeps the reading-box
			// size set for it: Snap used to replace it with the detected size (owner, 1 November 2026).
			const [bw, bh] = singleField.bubble;
			const origin: [number, number] = [
				Math.round(proposal.origin[0] + (proposal.bubble[0] - bw) / 2),
				Math.round(proposal.origin[1] + (proposal.bubble[1] - bh) / 2),
			];
			const geometry = { origin, bubble: singleField.bubble, rowGap: proposal.rowGap, colGap: proposal.colGap };
			// A different grid keeps one value per bubble and one column name per answer, as the Rows and Columns boxes do.
			const grid = proposal.rows !== singleField.rows || proposal.cols !== singleField.cols ? gridPatch(singleField, proposal.rows, proposal.cols) : {};
			changeField({ ...grid, ...geometry });
		} catch (error) {
			toast("error", "Could not snap", errorMessage(error));
		} finally {
			setRedetecting(false);
		}
	};

	const snapSelectedZone = async () => {
		// One read at a time: a second click while it runs is ignored.
		if (!singleZone || snapping) return;
		setSnapping(true);
		try {
			// The zone's Barcode type, as processing uses it (Code 39 Extended reads "Qa-x", not "Q+A-+X"; F31).
			const snapped = await snapZone({ ...source, rect: singleZone.rect, kind: singleZone.kind, symbology: singleZone.symbology });
			changeZone({ rect: snapped.rect ?? singleZone.rect, ...(snapped.value ? { value: snapped.value } : {}), ...(snapped.boxes ? { boxes: snapped.boxes } : {}) });
			if (snapped.value || snapped.boxes) toast("success", snapped.value ? `Read: ${snapped.value}` : `${snapped.boxes} box${snapped.boxes === 1 ? "" : "es"} found`);
			else toast("info", "Nothing to read here", snapped.message ?? undefined);
		} catch (error) {
			toast("error", "Could not read", errorMessage(error));
		} finally {
			setSnapping(false);
		}
	};

	const autodetect = async () => {
		if (!document) return;
		if (fields.length || zones.length) {
			const ok = await confirm({ title: "Add detected fields?", body: "CRATOR adds every bubble block, barcode and QR code it finds that is not already covered by your fields and zones.", confirmLabel: "Detect and add" });
			if (!ok) return;
		}
		setDetecting(true);
		try {
			// Questions continue after the highest one already drawn.
			const startLabel = nextQuestionNumber(fields);
			const result = await autodetectPage({ ...source, startLabel });
			// Skip detections that mostly overlap something already on the sheet.
			const existing = [...fields.map((field) => fieldBounds(field)), ...zones.map((zone) => zone.rect)];
			const covered = (rect: [number, number, number, number]) => existing.some((other) => overlapShare(rect, other) > 0.4);
			// Names and output columns stay unique: "Choice 2" with columns of its own.
			const names = usedNames(fields, zones);
			const columns = usedColumns(fields, zones);
			let nextLabel = startLabel;
			const newFields: BubbleField[] = [];
			for (const proposal of result.fields) {
				if (covered(fieldBounds(proposal as BubbleField))) continue;
				let field: BubbleField = { ...(proposal as BubbleField), id: newId("f") };
				delete (field as Proposal).confidence;
				delete (field as Proposal).detected;
				// Numbered blocks are numbered again in reading order, so a skipped block leaves no gap.
				if (!field.join && field.labels && !Array.isArray(field.labels)) {
					const count = fieldCount(field);
					field.labels = { ...field.labels, start: nextLabel };
					field.name = count > 1 ? `Questions ${nextLabel}-${nextLabel + count - 1}` : `Question ${nextLabel}`;
					nextLabel += count;
				}
				field = withUniqueName(field, names, columns);
				names.add(field.name.toLowerCase());
				for (const column of fieldColumns(field)) columns.add(column.toLowerCase());
				newFields.push(field);
			}
			const newZones = result.zones.filter((zone) => !covered(zone.rect)).map((zone) => ({ ...zone, id: newId("z"), autoName: true }) as Zone);
			const skipped = result.fields.length + result.zones.length - newFields.length - newZones.length;
			update((meta) => ({ ...meta, fields: [...meta.fields, ...newFields], zones: renameAutoZones([...meta.zones, ...newZones]) }));
			toast(
				"success",
				`Found ${newFields.length} bubble block${newFields.length === 1 ? "" : "s"} and ${newZones.length} zone${newZones.length === 1 ? "" : "s"}`,
				`${skipped ? `${skipped} already on the sheet were left as they are. ` : ""}Check names, types and question numbers in the layers list.`,
			);
		} catch (error) {
			toast("error", "Auto-detect failed", errorMessage(error));
		} finally {
			setDetecting(false);
		}
	};

	const savingRef = useRef(false);
	const save = async () => {
		// A box still being typed in commits on blur (into docRef at once): Ctrl+S saves what is on screen (F25).
		const active = window.document.activeElement as HTMLElement | null;
		if (active?.closest("input, textarea, select")) active.blur();
		// One save at a time: repeated Ctrl+S must not create duplicate templates.
		const current = docRef.current;
		if (!current || savingRef.current) return;
		savingRef.current = true;
		setSaving(true);
		try {
			const ordered = { ...current, crator: { ...current.crator, zones: renameAutoZones(current.crator.zones) } };
			if (!templateId && draft) {
				const response = await saveDraftTemplate(ordered, draft.info.draftId);
				setSavedJson(JSON.stringify(ordered));
				toast("success", "Template saved", response.template.name);
				allowNext();
				navigate(`templates/edit/${response.template.id}`, undefined, true);
			} else if (templateId) {
				const sheet = newSheetRef.current;
				// No unsaved changes: nothing is written; a template saved elsewhere since is shown instead (owner, 14
				// November 2026: an old tab's Save wrote its copy over a column order saved on the Results screen).
				if (!dirtyRef.current) {
					const fresh = await changedSince(TEMPLATE_API, templateId, baseRevision.current);
					if (fresh) {
						await takeSaved(templateId, fresh);
						toast("info", "Template reloaded", "It was saved somewhere else (another tab or the Results screen's Column order). This tab shows it as saved now; nothing was written.");
					} else toast("success", "Nothing to save", "The template is as saved.");
					return;
				}
				if (sheet?.match.level === "poor") {
					const ok = await confirm({
						title: "Save with this sheet?",
						body: `${sheetMatchText(sheet.match)} The picture is also what CRATOR compares a sheet with when its corner marks look unusual. Save only if the fields sit on the bubbles.`,
						confirmLabel: "Save with this sheet",
					});
					if (!ok) return;
				}
				// The new sheet's picture of the whole scan; the agent takes it from the sheet, never from here.
				const toSave = sheet
					? { ...ordered, crator: { ...ordered.crator, referenceFull: { file: "reference_full.jpg", rect: sheet.referenceRect } } }
					: ordered;
				const base = savedJsonRef.current ? (JSON.parse(savedJsonRef.current) as TemplateDocument) : toSave;
				const outcome = await saveWithoutOverwriting(TEMPLATE_API, templateId, base, toSave, baseRevision.current, sheet?.sheetId ?? null, basePicture.current);
				if (outcome.kind === "conflict") {
					setConflict({ conflicts: outcome.conflicts, theirs: outcome.theirs, fresh: outcome.fresh, toSave, sheet, current });
					return;
				}
				savedAs(current, toSave, outcome, sheet);
			}
		} catch (error) {
			toast("error", "Not saved", errorMessage(error));
		} finally {
			savingRef.current = false;
			setSaving(false);
		}
	};

	/** After a save: the tab shows what was written (with what was changed elsewhere and kept, when the save combined
	 * the two); edits made while saving stay unsaved. */
	const savedAs = (current: TemplateDocument, toSave: TemplateDocument, outcome: Extract<SaveOutcome, { kind: "saved" }>, sheet: SheetChange | null) => {
		const id = templateId as string;
		basePicture.current = outcome.summary.pictureRevision; // the pictures as this save left them
		if (!outcome.kept.length || docRef.current === current) {
			// Saved as ordered (auto-named zones by position).
			if (docRef.current === current) setDocument(outcome.document);
			setSavedJson(JSON.stringify(outcome.document));
			baseRevision.current = outcome.summary.revision ?? null;
		} else {
			// Combined with a save made elsewhere while this tab was being edited further: the next save must combine
			// again (a revision the file cannot have makes the agent refuse it), so the other changes are not lost.
			setSavedJson(JSON.stringify(toSave));
			baseRevision.current = "combined-while-editing";
		}
		if (sheet && newSheetRef.current === sheet) {
			setNewSheet(null);
			savedImage.current = null;
			setImage({ url: templateReferenceFullUrl(id, outcome.summary.updated), rect: sheet.referenceRect });
		}
		const kept = outcome.kept.length ? `Kept what was changed somewhere else meanwhile: ${outcome.kept.join(", ")}.` : outcome.summary.name;
		toast("success", "Template saved", kept);
	};

	/** This tab takes the template as saved now (its own unsaved changes, if any, are dropped). */
	const takeSaved = useCallback(
		async (id: string, fresh: Loaded) => {
			await showSaved(id, fresh);
			setHistory({ past: [], future: [] });
			setNewSheet(null);
			savedImage.current = null;
			setSelection([]);
		},
		[showSaved, setHistory, setNewSheet],
	);

	// A template saved elsewhere while this tab has no unsaved changes: shown when the tab is looked at again.
	useEffect(() => {
		if (!templateId) return;
		let last = 0;
		const check = () => {
			if (window.document.visibilityState === "hidden" || dirtyRef.current || savingRef.current || Date.now() - last < 2000) return;
			last = Date.now();
			changedSince(TEMPLATE_API, templateId, baseRevision.current)
				.then(async (fresh) => {
					if (!fresh || dirtyRef.current || savingRef.current) return;
					await takeSaved(templateId, fresh);
					toast("info", "Template reloaded", "It was saved somewhere else (another tab or the Results screen's Column order). This tab shows it as saved now.");
				})
				.catch(() => void 0);
		};
		window.addEventListener("focus", check);
		window.document.addEventListener("visibilitychange", check);
		return () => {
			window.removeEventListener("focus", check);
			window.document.removeEventListener("visibilitychange", check);
		};
	}, [templateId, takeSaved, toast]);

	const [conflict, setConflict] = useState<{ conflicts: string[]; theirs: string[]; fresh: Loaded; toSave: TemplateDocument; sheet: SheetChange | null; current: TemplateDocument } | null>(null);
	const [conflictBusy, setConflictBusy] = useState(false);
	const reloadFromConflict = async () => {
		if (!conflict || !templateId) return;
		await takeSaved(templateId, conflict.fresh);
		setConflict(null);
		toast("info", "Template reloaded", "This tab shows the template as saved now. Your changes here were not saved.");
	};
	const overwriteFromConflict = async () => {
		if (!conflict || !templateId) return;
		setConflictBusy(true);
		try {
			// Written over the template as it was just read; if it changes yet again meanwhile, combined or asked again.
			const outcome = await saveWithoutOverwriting(TEMPLATE_API, templateId, conflict.fresh.document, conflict.toSave, conflict.fresh.summary.revision ?? null, conflict.sheet?.sheetId ?? null, conflict.fresh.summary.pictureRevision);
			if (outcome.kind === "conflict") {
				setConflict({ ...conflict, conflicts: outcome.conflicts, theirs: outcome.theirs, fresh: outcome.fresh });
				return;
			}
			setConflict(null);
			savedAs(conflict.current, conflict.toSave, outcome, conflict.sheet);
		} catch (error) {
			toast("error", "Not saved", errorMessage(error));
		} finally {
			setConflictBusy(false);
		}
	};

	// ------------------------------------------------------------- the sheet under the template

	const chooseSheet = () => sheetInput.current?.click();
	const takeSheet = async (file: File | undefined) => {
		if (!file || !templateId || readOnlyRef.current) return;
		setSheetBusy(true);
		try {
			const sheet = await changeTemplateSheet(templateId, file);
			if (!newSheetRef.current) savedImage.current = image;
			setNewSheet(sheet);
			setImage({ url: draftReferenceFullUrl(sheet.sheetId, sheet.version), rect: sheet.referenceRect });
			for (const warning of sheet.warnings) toast("info", "About the new sheet", warning);
		} catch (error) {
			toast("error", "Sheet not changed", errorMessage(error));
		} finally {
			setSheetBusy(false);
		}
	};
	const putBackSheet = () => {
		setImage(savedImage.current);
		savedImage.current = null;
		setNewSheet(null);
	};

	// ------------------------------------------------------------- selection helpers

	// The Layers list: in page order, or as arranged by dragging (layerOrder). The result columns follow it.
	const layerOrder = document?.crator.layerOrder;
	const layers = useMemo(
		() =>
			layerSequence(
				[
					...fields.map((field) => ({ ref: { type: "field" as const, id: field.id }, rect: fieldBounds(field), name: field.name, detail: fieldSummary(field), kind: field.kind as string, locked: Boolean(field.locked), field })),
					...zones.map((zone) => ({ ref: { type: "zone" as const, id: zone.id }, rect: zone.rect, name: zone.name, detail: ZONE_LABEL[zone.kind] ?? zone.kind, kind: zone.kind as string, locked: Boolean(zone.locked), zone })),
				],
				(item) => item.ref.id,
				(item) => item.rect,
				layerOrder,
			),
		[fields, zones, layerOrder],
	);
	const [layerDrag, setLayerDrag] = useState<Set<string> | null>(null);
	const [layerDrop, setLayerDrop] = useState<{ key: string; after: boolean } | null>(null);
	const [columnsHelp, setColumnsHelp] = useState(false);
	const [columnOrderOpen, setColumnOrderOpen] = useState(false);

	// The result files' columns as this template sets them (owner, 10 November 2026: "parity between the results and
	// the layers"): its columns in the Layers order (or the order saved for it), CRATOR's own among them, with titles.
	const templateMeta = document?.crator;
	const columnEntries = useMemo(() => (templateMeta ? resultColumns(templateMeta, layers) : []), [templateMeta, layers]);
	// The corrected-value columns of the first window checked with AI (src/generic/correction.py value_columns, ADR-068).
	const aiValueColumns = useMemo(() => {
		const window = zones.find((zone) => zone.kind === "correction" && zone.ai === true);
		return window ? windowValueColumns(window) : [];
	}, [zones]);
	// CRATOR's optional columns of this template: Handwriting To Check (handwriting or boxed characters) and Correction
	// (printed details, SilverZone 11 November 2026).
	const hasCheckColumn = useMemo(() => {
		const own = new Set(columnEntries.map((entry) => entry.column));
		const keys: string[] = [];
		// The corrected values of the window checked with AI (ADR-068) are listed in Handwriting To Check when unclear.
		if (zones.some((zone) => (zone.kind === "handwriting" || zone.kind === "icr") && itemColumns({ zone }).some((column) => own.has(column))) || aiValueColumns.length)
			keys.push("check");
		// A correction window (ADR-064) gives the Correction column.
		if (zones.some((zone) => zone.kind === "correction")) keys.push("correction");
		return keys;
	}, [zones, columnEntries, aiValueColumns]);
	const columnRows = useMemo(
		() =>
			layoutRows(
				templateMeta?.resultLayout,
				columnEntries.map((entry) => entry.column),
				hasCheckColumn,
				templateMeta?.resultTitles,
				templateMeta?.resultHidden,
				[...zones.filter((zone) => zone.kind === "handwriting" || zone.kind === "icr").flatMap((zone) => itemColumns({ zone })), ...aiValueColumns],
			),
		[templateMeta?.resultLayout, templateMeta?.resultTitles, templateMeta?.resultHidden, columnEntries, hasCheckColumn, zones, aiValueColumns],
	);

	/** CRATOR's own columns kept after the column they followed when the template's columns change order. */
	const anchored = (meta: TemplateDocument["crator"], next: TemplateDocument["crator"], before: string[], after: string[]): TemplateDocument["crator"] => {
		if (!meta.resultLayout?.length) return next;
		const layout = anchoredLayout(meta.resultLayout, before, after, hasCheckColumn);
		const { resultLayout: _old, ...rest } = next;
		return isDefaultLayout(layout, after, hasCheckColumn) ? rest : { ...rest, resultLayout: layout };
	};

	/** The template with its Layers in ``order`` (layer ids; none: page order). The result columns follow the list
	 * (owner, 1 November 2026); with a column order saved for the template, each layer's columns move as a block
	 * and the saved order stays (10 November 2026: Results and the Layers in step). */
	const withLayerOrder = (meta: TemplateDocument["crator"], order: string[] | undefined): TemplateDocument["crator"] => {
		const { layerOrder: _old, ...rest } = meta;
		const next: TemplateDocument["crator"] = order?.length ? { ...rest, layerOrder: order } : rest;
		const entries = resultColumns(meta, layers);
		const arranged = layerSequence(layers, (layer) => layer.ref.id, (layer) => layer.rect, order);
		const rank = new Map(arranged.map((layer, at) => [layers.indexOf(layer), at]));
		const before = entries.map((entry) => entry.column);
		const after = columnsForLayers(entries, rank);
		if (meta.columns?.length) next.columns = after;
		return anchored(meta, next, before, after);
	};

	/** Put layers at ``index`` of the list (drag, Alt+Up/Down): their columns move with them. */
	const moveLayers = (moving: Set<string>, index: number) => {
		const keys = layers.map((layer) => refKey(layer.ref));
		const next = movedKeys(keys, moving, index);
		if (next.every((key, at) => key === keys[at])) return;
		const idOf = new Map(layers.map((layer) => [refKey(layer.ref), layer.ref.id]));
		update((meta) => withLayerOrder(meta, next.map((key) => idOf.get(key) as string)));
	};
	const sortLayersByPage = () => update((meta) => withLayerOrder(meta, undefined));
	/** "Follow this list": the columns in the Layers order again (a saved order dropped), CRATOR's where they were. */
	const followLayers = () =>
		update((meta) => {
			const { columns: _saved, ...rest } = meta;
			const before = resultColumns(meta, layers).map((entry) => entry.column);
			const after = resultColumns(rest, layers).map((entry) => entry.column);
			return anchored(meta, rest, before, after);
		});

	/** Column order applied in the drawer (the same dialog as on the Results screen): the template's columns in that
	 * order, CRATOR's among them, the titles, and the Layers list arranged the same way. */
	const applyColumnOrder = (rows: ResultColumn[]) => {
		if (!templateMeta) return;
		const names = rows.filter((row) => !row.fixed).map((row) => row.name);
		const order = layersForColumns(columnEntries, names, layers.length).map((at) => layers[at].ref.id);
		const sameLayers = order.every((id, at) => id === layers[at].ref.id);
		const arranged = order.map((id) => layers.find((layer) => layer.ref.id === id) as (typeof layers)[number]);
		const layout = toLayout(rows);
		const titles = titlesOf(rows);
		const hidden = hiddenOf(rows);
		update((meta) => {
			const { columns: _columns, resultLayout: _layout, resultTitles: _titles, resultHidden: _hidden, ...rest } = meta;
			const next: TemplateDocument["crator"] = sameLayers ? rest : { ...rest, layerOrder: order };
			// A saved order only when the Layers alone do not give it (single columns placed among others).
			const natural = resultColumns({ ...next, columns: undefined }, arranged).map((entry) => entry.column);
			if (natural.join("\n") !== names.join("\n")) next.columns = names;
			if (!isDefaultLayout(layout, names, hasCheckColumn)) next.resultLayout = layout;
			if (titles.columns || titles.fixed) next.resultTitles = titles;
			if (hasHidden(hidden)) next.resultHidden = hidden; // left out of the result files (14 November 2026)
			return next;
		});
		setColumnOrderOpen(false);
	};
	/** Drag a layer by its handle: the selection moves with it when the row is part of it. */
	const layerReorder = (key: string, index: number) =>
		readOnly
			? undefined
			: {
					onDragStart: () => setLayerDrag(selected.some((ref) => refKey(ref) === key) ? new Set(selected.map(refKey)) : new Set([key])),
					onDragOver: (event: React.DragEvent) => {
						if (!layerDrag) return;
						event.preventDefault();
						event.dataTransfer.dropEffect = "move";
						const box = (event.currentTarget as HTMLElement).getBoundingClientRect();
						const after = event.clientY > box.top + box.height / 2;
						if (layerDrop?.key !== key || layerDrop.after !== after) setLayerDrop({ key, after });
					},
					onDrop: (event: React.DragEvent) => {
						event.preventDefault();
						if (layerDrag && layerDrop) moveLayers(layerDrag, index + (layerDrop.after ? 1 : 0));
						setLayerDrag(null);
						setLayerDrop(null);
					},
					onDragEnd: () => {
						setLayerDrag(null);
						setLayerDrop(null);
					},
					drop: layerDrag && layerDrop?.key === key && !layerDrag.has(key) ? (layerDrop.after ? ("after" as const) : ("before" as const)) : null,
					dragging: Boolean(layerDrag?.has(key)),
				};

	const selectFromLayers = (ref: ItemRef, event: React.MouseEvent) => {
		const key = refKey(ref);
		if (event.shiftKey && anchor.current) {
			const keys = layers.map((item) => refKey(item.ref));
			const a = keys.indexOf(refKey(anchor.current));
			const b = keys.indexOf(key);
			if (a >= 0 && b >= 0) {
				const [from, to] = a < b ? [a, b] : [b, a];
				setSelection(layers.slice(from, to + 1).map((item) => item.ref));
				return;
			}
		}
		if (event.ctrlKey || event.metaKey) {
			setSelection((current) => (current.some((item) => refKey(item) === key) ? current.filter((item) => refKey(item) !== key) : [...current, ref]));
		} else setSelection([ref]);
		anchor.current = ref;
	};

	const selectAll = () => setSelection(layers.filter((item) => !item.locked && !hidden.has(refKey(item.ref))).map((item) => item.ref));

	const copySelection = () => {
		clipboard.current = {
			fields: selected.filter((ref) => ref.type === "field").map((ref) => JSON.parse(JSON.stringify(fieldById.get(ref.id)))),
			zones: selected.filter((ref) => ref.type === "zone").map((ref) => JSON.parse(JSON.stringify(zoneById.get(ref.id)))),
			pastes: 0,
		};
	};

	// ------------------------------------------------------------- keyboard

	useEffect(() => {
		const onKey = (event: KeyboardEvent) => {
			// Keys pressed inside a dialog (Test, confirm, shortcuts) belong to the dialog.
			if (window.document.querySelector(".dialog-backdrop")) return;
			const target = event.target as HTMLElement;
			const typing = Boolean(target.closest?.("input, textarea, select, [contenteditable]"));
			const mod = event.ctrlKey || event.metaKey;
			const key = event.key.toLowerCase();
			if (mod && key === "s") {
				event.preventDefault();
				if (!readOnly) void save();
				return;
			}
			if (typing) return;
			// View
			if (mod && (key === "=" || key === "+")) {
				event.preventDefault();
				canvas.current?.zoomStep(1);
				return;
			}
			if (mod && (key === "-" || key === "_")) {
				event.preventDefault();
				canvas.current?.zoomStep(-1);
				return;
			}
			if (mod && key === "0") {
				event.preventDefault();
				canvas.current?.fit();
				return;
			}
			// 100%: Ctrl+1 as in desktop tools, Shift+0 where the browser keeps Ctrl+1 for tabs.
			if ((mod && key === "1") || (event.shiftKey && !mod && !event.altKey && event.code === "Digit0")) {
				event.preventDefault();
				canvas.current?.actual();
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
			if (mod && key === "a") {
				event.preventDefault();
				selectAll();
				return;
			}
			if (mod && key === "c") {
				if (selected.length) copySelection();
				return;
			}
			if (mod && key === "v") {
				event.preventDefault();
				const copied = clipboard.current;
				if (readOnly || (!copied.fields.length && !copied.zones.length)) return;
				copied.pastes += 1;
				cloneItems(copied.fields, copied.zones, copied.pastes);
				return;
			}
			if (mod && key === "d") {
				event.preventDefault();
				duplicateItems();
				return;
			}
			if (mod && (key === "/" || event.code === "Slash")) {
				event.preventDefault();
				if (!readOnly) toggleLock();
				return;
			}
			// Arrange (Alt + letter, by physical key so it works on every keyboard layout)
			if (event.altKey && !mod) {
				// Alt+Up/Down: the selection up or down the Layers list (and the result columns).
				if ((event.key === "ArrowUp" || event.key === "ArrowDown") && selected.length && !readOnly) {
					event.preventDefault();
					const keys = layers.map((layer) => refKey(layer.ref));
					const moving = new Set(selected.map(refKey));
					const at = keys.flatMap((key, index) => (moving.has(key) ? [index] : []));
					if (at.length) moveLayers(moving, event.key === "ArrowUp" ? Math.max(0, at[0] - 1) : Math.min(keys.length, at[at.length - 1] + 2));
					return;
				}
				const align: Record<string, AlignEdge> = { KeyA: "left", KeyD: "right", KeyH: "center", KeyW: "top", KeyS: "bottom", KeyV: "middle" };
				if (event.shiftKey && (event.code === "KeyH" || event.code === "KeyV")) {
					event.preventDefault();
					distribute(event.code === "KeyH" ? "x" : "y");
					return;
				}
				if (align[event.code]) {
					event.preventDefault();
					arrange(align[event.code]);
				}
				return;
			}
			if (event.key === "?") {
				event.preventDefault();
				setShortcutsOpen(true);
				return;
			}
			if (event.key === "Escape") {
				if (tool !== "select") setTool("select");
				else setSelection([]);
				return;
			}
			if ((event.key === "Delete" || event.key === "Backspace") && selected.length && !readOnly) {
				event.preventDefault();
				removeItems(selected);
				return;
			}
			if (event.key.startsWith("Arrow") && selected.length && !readOnly) {
				event.preventDefault();
				const step = event.shiftKey ? 10 : 1;
				nudge(event.key === "ArrowLeft" ? -step : event.key === "ArrowRight" ? step : 0, event.key === "ArrowUp" ? -step : event.key === "ArrowDown" ? step : 0);
				return;
			}
			if (mod || event.altKey) return;
			if (key === "v") setTool("select");
			else if (key === "h") setTool("hand");
			else {
				const match = [...FIELD_TOOLS, ...ZONE_TOOLS].find((item) => item.key === key);
				if (match && !readOnly) setTool(match.kind);
			}
		};
		window.addEventListener("keydown", onKey);
		return () => window.removeEventListener("keydown", onKey);
	});

	const leave = () => leaveTo("templates");

	if (loadError) {
		return (
			<div className="page">
				<Notice tone="error" title="Template could not be opened" action={<Button size="sm" onClick={() => navigate("templates")}>Back</Button>}>
					{loadError}
				</Notice>
			</div>
		);
	}
	if (!document) {
		return (
			<div className="page">
				<div className="skeleton" style={{ height: 500 }} />
			</div>
		);
	}

	// ------------------------------------------------------------- render pieces

	const railSections: RailSection[] = [
		{
			id: "tools",
			label: "Tools",
			items: [
				{ id: "select", label: "Select", icon: TOOL_ICONS.select, keys: "V", desc: "Click to select, drag to move. Drag on empty space to select an area; Shift+click adds.", active: tool === "select", onSelect: () => setTool("select") },
				{ id: "hand", label: "Hand", icon: TOOL_ICONS.hand, keys: "H", desc: "Drag to move around the sheet. Hold Space for the hand while using any tool.", active: tool === "hand", onSelect: () => setTool("hand") },
			],
		},
		{
			id: "bubbles",
			label: "Bubbles",
			items: FIELD_TOOLS.map((item) => ({ id: item.kind, label: item.label, icon: TOOL_ICONS[item.kind], keys: item.key.toUpperCase(), desc: item.hint, active: tool === item.kind, disabled: readOnly, onSelect: () => setTool(item.kind) })),
		},
		{
			id: "zones",
			label: "Zones",
			items: ZONE_TOOLS.map((item) => ({ id: item.kind, label: item.label, icon: TOOL_ICONS[item.kind], keys: item.key.toUpperCase(), desc: item.hint, active: tool === item.kind, disabled: readOnly, onSelect: () => setTool(item.kind) })),
		},
	];

	const activeTool = [...FIELD_TOOLS, ...ZONE_TOOLS].find((item) => item.kind === tool);
	const singleRect = selected.length === 1 ? boundsOf(selected[0]) : null;
	const allSelectedLocked = selected.length > 0 && selected.every((ref) => isLocked(ref));
	const allSelectedHidden = selected.length > 0 && selected.every((ref) => hidden.has(refKey(ref)));

	const optionsBar = (
		<div className="ws-options" role="toolbar" aria-label="Tool options">
			{valueBox && valueBoxZone?.kind === "correction" ? (
				<>
					<span className="ws-options-tool">
						{TOOL_ICONS.correction} Print box {valueBoxZone.printBoxes?.[valueBox.index]?.name ?? ""}
					</span>
					<span className="ws-options-hint">Drag over the part of “{valueBoxZone.name}” where it is printed. Esc to stop.</span>
				</>
			) : valueBox && valueBoxZone ? (
				<>
					<span className="ws-options-tool">
						{TOOL_ICONS.handwriting} Box of {valueBoxZone.outputs?.[valueBox.index]?.name ?? "the value"}
					</span>
					<span className="ws-options-hint">Drag over the part of “{valueBoxZone.name}” where it is written: the offline reader reads that part, AI the whole box. Esc to stop.</span>
				</>
			) : tool !== "select" && tool !== "hand" && activeTool ? (
				<>
					<span className="ws-options-tool">
						{TOOL_ICONS[tool]} {activeTool.label}
					</span>
					<span className="ws-options-hint">Drag a box over the area on the sheet. {activeTool.hint} Esc to stop.</span>
				</>
			) : tool === "hand" ? (
				<>
					<span className="ws-options-tool">{TOOL_ICONS.hand} Hand</span>
					<span className="ws-options-hint">Drag to move around the sheet. Ctrl+wheel to zoom. V for Select.</span>
				</>
			) : selected.length ? (
				<>
					<span className="ws-options-tool">
						{selected.length === 1 ? (
							<>
								{TOOL_ICONS[(itemOf(selected[0]) as BubbleField)?.kind ?? (itemOf(selected[0]) as Zone)?.kind] ?? TOOL_ICONS.select} {(itemOf(selected[0]) as { name: string }).name}
							</>
						) : (
							<>{selected.length} selected</>
						)}
					</span>
					{singleRect && (
						<span className="ws-options-group" aria-label="Position and size">
							{(["X", "Y", "W", "H"] as const).map((label, index) => (
								<Fragment key={label}>
									{label === "H" && <LinkToggle linked={sizeLinked} onToggle={() => setSizeLinked(!sizeLinked)} disabled={readOnly || isLocked(selected[0])} tipSide="bottom" />}
									<OptionNumber
										label={label}
										value={Math.round(singleRect[index])}
										disabled={readOnly || isLocked(selected[0])}
										onChange={(value) => {
											const current = docRef.current;
											if (!current) return;
											const rect = [...singleRect] as Rect;
											if (index >= 2 && sizeLinked) [rect[2], rect[3]] = linkedSize([singleRect[2], singleRect[3]], (index - 2) as 0 | 1, value, 4);
											else rect[index] = value;
											commit(index < 2 ? translate(current, [selected[0]], rect[0] - singleRect[0], rect[1] - singleRect[1]) : reshape(current, selected[0], rect), { guard: true });
										}}
									/>
								</Fragment>
							))}
						</span>
					)}
					{selected.length > 1 && (
						<span className="ws-options-group" aria-label="Align">
							{ALIGN_COMMANDS.map((command) => (
								<IconButton key={command.edge} size="sm" label={command.label} data-tip-key={command.keys} tipSide="bottom" onClick={() => arrange(command.edge)} disabled={readOnly || movable.length < 2}>
									{command.icon}
								</IconButton>
							))}
							<IconButton size="sm" label="Distribute horizontally" data-tip-key="Alt+Shift+H" tipSide="bottom" onClick={() => distribute("x")} disabled={readOnly || movable.length < 3}>
								<ArrowsHorizontal size={16} />
							</IconButton>
							<IconButton size="sm" label="Distribute vertically" data-tip-key="Alt+Shift+V" tipSide="bottom" onClick={() => distribute("y")} disabled={readOnly || movable.length < 3}>
								<ArrowsVertical size={16} />
							</IconButton>
						</span>
					)}
					<span className="ws-options-group">
						<IconButton size="sm" label={allSelectedLocked ? "Unlock" : "Lock in place"} data-tip-key="Ctrl+/" tipSide="bottom" active={allSelectedLocked} onClick={() => toggleLock()} disabled={readOnly}>
							{allSelectedLocked ? <Lock size={15} weight="fill" /> : <LockSimpleOpen size={15} />}
						</IconButton>
						<IconButton size="sm" label={allSelectedHidden ? "Show on the page" : "Hide on the page"} data-tip-desc="Only while editing: hidden items are still read and saved." tipSide="bottom" active={allSelectedHidden} onClick={() => toggleHidden(selected)}>
							{allSelectedHidden ? <EyeSlash size={15} /> : <Eye size={15} />}
						</IconButton>
						<IconButton size="sm" label="Duplicate" data-tip-key="Ctrl+D" tipSide="bottom" onClick={() => duplicateItems()} disabled={readOnly}>
							<Copy size={15} />
						</IconButton>
						<IconButton size="sm" label="Delete" data-tip-key="Del" tipSide="bottom" onClick={() => removeItems(selected)} disabled={readOnly || !movable.length}>
							<Trash size={15} />
						</IconButton>
					</span>
				</>
			) : (
				<>
					<span className="ws-options-tool">{TOOL_ICONS.select} Select</span>
					<span className="ws-options-hint">Click an item to select it · Shift+click to add · drag on empty space to select an area · Space+drag to move around</span>
				</>
			)}
			<span className="ws-options-spacer" />
			<span className="ws-options-group">
				<IconButton size="sm" label={snapOn ? "Smart guides on" : "Smart guides off"} data-tip-desc="Snap edges and centres to other items and the page while moving, resizing and drawing. Hold Ctrl to move freely." tipSide="bottom" active={snapOn} aria-pressed={snapOn} onClick={() => setSnapOn(!snapOn)}>
					<Magnet size={15} />
				</IconButton>
				<IconButton size="sm" label="Keyboard shortcuts" data-tip-key="?" tipSide="bottom" onClick={() => setShortcutsOpen(true)}>
					<Keyboard size={15} />
				</IconButton>
			</span>
		</div>
	);

	const statusBar = (
		<div className="ws-status">
			<span className="ws-status-pos">{cursor ? `x ${Math.round(cursor[0])}  y ${Math.round(cursor[1])} px` : `${page[0]} × ${page[1]} px`}</span>
			<span className="ws-status-hint">
				{selected.length
					? `${selected.length} selected${movable.length < selected.length ? ` · ${selected.length - movable.length} locked` : ""} · arrows nudge · Ctrl+D duplicate · Del delete`
					: `${fields.length} bubble block${fields.length === 1 ? "" : "s"} · ${zones.length} zone${zones.length === 1 ? "" : "s"}${image?.rect ? " · the dashed outline is the marker frame" : ""}`}
			</span>
			<span className="ws-zoom">
				<IconButton size="sm" label="Zoom out" data-tip-key="Ctrl+-" disabled={zoom <= MIN_SCALE * 1.001} onClick={() => canvas.current?.zoomStep(-1)}>
					<MagnifyingGlassMinus size={15} />
				</IconButton>
				<button type="button" className="ws-zoom-value" onClick={() => canvas.current?.actual()} data-tip="Actual size (100%)" data-tip-key="Shift+0">
					{Math.round(zoom * 100)}%
				</button>
				<IconButton size="sm" label="Zoom in" data-tip-key="Ctrl+=" disabled={zoom >= MAX_SCALE * 0.999} onClick={() => canvas.current?.zoomStep(1)}>
					<MagnifyingGlassPlus size={15} />
				</IconButton>
				<IconButton size="sm" label="Fit the sheet" data-tip-key="Ctrl+0" onClick={() => canvas.current?.fit()}>
					<CornersOut size={15} />
				</IconButton>
			</span>
		</div>
	);

	let properties: ReactNode;
	if (singleField) {
		properties = (
			<>
				<div className="inspector-head">
					<div className="inspector-head-row">
						<div className="col" style={{ gap: 2 }}>
							<h3>{singleField.name}</h3>
							<span className="xsmall muted">{fieldSummary(singleField)}</span>
						</div>
						<DefaultsButton isDefault={fieldIsDefault(singleField)} onClick={() => changeField(fieldDefaultsPatch(singleField))} disabled={readOnly} disabledReason={READ_ONLY_REASON} what="this block's options (its type, position, size and names stay)" />
					</div>
				</div>
				<FieldInspector field={singleField} others={fields.filter((item) => item.id !== singleField.id)} onChange={changeField} onRename={renameField} onDelete={() => removeItems(selected)} onDuplicate={() => duplicateItems()} onRedetect={redetect} redetecting={redetecting} onToggleLock={() => toggleLock()} readOnly={readOnly} />
			</>
		);
	} else if (singleZone) {
		properties = (
			<>
				<div className="inspector-head">
					<div className="inspector-head-row">
						<div className="col" style={{ gap: 2 }}>
							<h3>{singleZone.name}</h3>
							<span className="xsmall muted">{ZONE_LABEL[singleZone.kind]}</span>
						</div>
						<DefaultsButton isDefault={zoneIsDefault(singleZone, handwritingEngine)} onClick={() => changeZone(zoneDefaultsPatch(singleZone, handwritingEngine))} disabled={readOnly} disabledReason={READ_ONLY_REASON} what="this zone's options (its position, size and name stay)" />
					</div>
				</div>
				<ZoneInspector
					zone={singleZone} symbologies={symbologies} onChange={changeZone} onDelete={() => removeItems(selected)} onSnap={snapSelectedZone} snapping={snapping} onToggleLock={() => toggleLock()} readOnly={readOnly}
					source={source}
					drawingValue={valueBox && valueBox.zoneId === singleZone.id ? valueBox.index : null}
					onDrawValueBox={(index) => {
						setValueBox(index === null ? null : { zoneId: singleZone.id, index });
						setTool(index === null ? "select" : singleZone.kind === "correction" ? "correction" : "handwriting");
					}}
					instructions={document?.crator.handwritingInstructions ?? ""}
					onInstructions={(text) => update((meta) => ({ ...meta, handwritingInstructions: text.trim() ? text : undefined }), { coalesce: "template:ai-instructions" })}
					columnWriters={singleZone.kind === "correction" && document ? columnWriters(document.crator) : undefined}
				/>
			</>
		);
	} else if (selected.length > 1) {
		const fieldCountSel = selected.filter((ref) => ref.type === "field").length;
		const zoneCountSel = selected.length - fieldCountSel;
		properties = (
			<>
				<div className="inspector-head">
					<h3>{selected.length} items selected</h3>
				</div>
				<MultiInspector
					count={selected.length}
					summary={[fieldCountSel ? `${fieldCountSel} bubble block${fieldCountSel === 1 ? "" : "s"}` : "", zoneCountSel ? `${zoneCountSel} zone${zoneCountSel === 1 ? "" : "s"}` : ""].filter(Boolean).join(" and ")}
					movable={movable.length}
					allLocked={allSelectedLocked}
					onAlign={arrange}
					onDistribute={distribute}
					onMatch={matchSize}
					onToggleLock={() => toggleLock()}
					onDuplicate={() => duplicateItems()}
					onDelete={() => removeItems(selected)}
					readOnly={readOnly}
				/>
			</>
		);
	} else {
		properties = (
			<>
				<div className="inspector-head">
					<h3>Template</h3>
					<span className="xsmall muted">Select an item on the sheet or in the layers to edit it.</span>
				</div>
				<TemplateSettings document={document} readOnly={readOnly} onChange={(patch, coalesce) => update((meta) => ({ ...meta, ...patch }), { coalesce: coalesce ? `template:${coalesce}` : undefined })} />
			</>
		);
	}

	const layersPanel = (
		<>
			<div className="ws-panel-head">
				<h3>Layers</h3>
				<span className="count">{layers.length}</span>
				<span className="ws-options-spacer" />
				<Button
					size="sm"
					variant="ghost"
					icon={<Columns size={13} />}
					onClick={() => setColumnOrderOpen(true)}
					disabled={!layers.length || readOnly}
					data-tip="Column order"
					data-tip-desc={readOnly ? READ_ONLY_REASON : "The order and titles of the result columns, CRATOR's own (File, Error, File Path, ...) too: the same as Column order on the Results screen. The Layers follow it."}
				>
					Columns
				</Button>
				{hidden.size > 0 && (
					<Button size="sm" variant="ghost" icon={<Eye size={13} />} onClick={() => setHidden(new Set())}>
						Show all
					</Button>
				)}
			</div>
			<div className="ws-panel-body">
				{layers.length > 0 && (
					// The result files list the columns in this order (owner, 1 November 2026), unless an order was saved from Results.
					<p className="layers-columns-note xsmall muted">
						{document?.crator.columns?.length ? (
							<>
								The result files use a column order saved for this template.{" "}
								<button
									type="button"
									className="link-button"
									disabled={readOnly}
									onClick={followLayers}
									data-tip="Follow the layers"
									data-tip-desc="The result columns then follow this list again."
								>
									Follow this list
								</button>
							</>
						) : layerOrder?.length ? (
							<>
								The result files list the columns in this order, as you arranged it. New items join the bottom.{" "}
								<button type="button" className="link-button" disabled={readOnly} onClick={sortLayersByPage} data-tip="Sort top to bottom" data-tip-desc="The list, and the result columns, follow the page again: top to bottom, then left to right.">
									Sort top to bottom
								</button>
							</>
						) : (
							"The result files list the columns in this order. Drag a layer by its handle to move its columns."
						)}{" "}
						<IconButton size="sm" label="How the result columns are arranged" onClick={() => setColumnsHelp(true)}>
							<Info size={13} />
						</IconButton>
					</p>
				)}
				{layers.length ? (
					<div className="ws-layers" role="list">
						{layers.map((layer, index) => {
							const key = refKey(layer.ref);
							return (
								<LayerRow
									key={key}
									layerKey={key}
									reorder={layerReorder(key, index)}
									icon={TOOL_ICONS[layer.kind] ?? TOOL_ICONS.mcq}
									name={layer.name}
									detail={layer.detail}
									selected={selected.some((ref) => refKey(ref) === key)}
									locked={layer.locked}
									hidden={hidden.has(key)}
									onSelect={(event) => selectFromLayers(layer.ref, event)}
									onToggleLock={() => (readOnly ? undefined : setLocked([layer.ref], !layer.locked))}
									lockDisabled={readOnly ? "Built-in templates are read-only. To change this one, use Copy and edit on the Templates screen." : undefined}
									onToggleHidden={() => toggleHidden([layer.ref])}
									onHover={(inside) => setHoverKey(inside ? key : null)}
									onReveal={() => canvas.current?.reveal(layer.rect)}
								/>
							);
						})}
					</div>
				) : (
					<p className="ws-layers-empty">Pick a tool on the left and drag a box over the sheet, or use Auto-detect.</p>
				)}
			</div>
		</>
	);

	return (
		<div className="page full">
			<div className="topbar">
				<div className="topbar-title">
					<IconButton label="Back to templates" tipSide="bottom" onClick={leave}>
						<CaretLeft size={16} />
					</IconButton>
					<h1 className="truncate">{document.crator.name}</h1>
					{readOnly ? <span className="badge outline">Built-in · read-only</span> : dirty ? <span className="badge review">Unsaved</span> : <span className="badge ok">Saved</span>}
					{validation && !validation.ok && (
						<span className="badge error" data-tip="Fix this before saving" data-tip-desc={validation.error} data-tip-side="bottom">
							<Warning size={12} weight="fill" /> {validation.error && validation.error.length > 60 ? `${validation.error.slice(0, 60)}…` : validation.error}
						</span>
					)}
					{validation?.ok && (
						<span className="crumb">
							{plural(validation.questions ?? 0, "question")} · {plural(validation.columns?.length ?? 0, "column")}
						</span>
					)}
					<GuideLink id="drawer" title="Template drawer" newTab />
				</div>
				<div className="topbar-actions">
					<IconButton label="Undo" data-tip-key="Ctrl+Z" tipSide="bottom" onClick={undo} disabled={!history.past.length}>
						<ArrowArcLeft size={16} />
					</IconButton>
					<IconButton label="Redo" data-tip-key="Ctrl+Shift+Z" tipSide="bottom" onClick={redo} disabled={!history.future.length}>
						<ArrowArcRight size={16} />
					</IconButton>
					<Button size="sm" icon={<MagicWand size={14} />} onClick={autodetect} loading={detecting} disabled={readOnly || !image} data-tip="Auto-detect" data-tip-desc="Finds bubble blocks, barcodes, QR codes and box rows on the sheet and adds the ones not already drawn." data-tip-side="bottom">
						Auto-detect
					</Button>
					{templateId && (
						<Button
							size="sm"
							icon={<ImageIcon size={14} />}
							onClick={chooseSheet}
							loading={sheetBusy}
							disabled={readOnly}
							data-tip={readOnly ? "Built-in templates are read-only" : image ? "Change the sheet under the template" : "Add a sheet under the template"}
							data-tip-desc={
								readOnly
									? "To change this one, use Copy and edit on the Templates screen."
									: "A scan of this sheet to show under the fields. CRATOR lines it up as it lines up every sheet it reads; the fields and the reading settings stay as they are. Save keeps it."
							}
							data-tip-side="bottom"
						>
							{image ? "Change sheet" : "Add sheet"}
						</Button>
					)}
					<input
						ref={sheetInput}
						type="file"
						hidden
						accept=".jpg,.jpeg,.png,.tif,.tiff,.bmp,.webp,.pdf"
						onChange={(event) => {
							const file = event.target.files?.[0];
							event.target.value = "";
							void takeSheet(file);
						}}
					/>
					<Button size="sm" icon={<Flask size={14} />} onClick={() => setTestOpen(true)} disabled={!validation?.ok} data-tip="Test on sample sheets" data-tip-desc="Reads a few real sheets with this template exactly as a full run would." data-tip-side="bottom">
						Test
					</Button>
					<Button size="sm" variant="primary" icon={<FloppyDisk size={14} />} onClick={save} loading={saving} disabled={readOnly || !validation?.ok} data-tip="Save" data-tip-key="Ctrl+S" data-tip-side="bottom">
						Save
					</Button>
				</div>
			</div>
			{optionsBar}
			<div className="editor-layout">
				<ToolRail ariaLabel="Drawing tools" sections={railSections} expanded={railExpanded} onToggle={() => setRailExpanded(!railExpanded)} />
				<div className="editor-center">
					{newSheet && (
						<div className="editor-sheet-note">
							<Notice
								tone={newSheet.match.level === "low" || newSheet.match.level === "poor" ? "warning" : "info"}
								title="New sheet, not saved yet"
								action={
									<Button size="sm" variant="ghost" onClick={putBackSheet}>
										Put back the saved sheet
									</Button>
								}
							>
								{sheetMatchText(newSheet.match)} Save keeps it; the fields and the reading settings stay as they are.
							</Notice>
						</div>
					)}
					{image ? (
						<EditorCanvas
							ref={canvas}
							imageUrl={image.url}
							imageRect={image.rect}
							page={page}
							fields={fields}
							zones={zones}
							selection={selected}
							hidden={hidden}
							hoverKey={hoverKey}
							tool={tool}
							snap={snapOn}
							readOnly={readOnly}
							busyRect={busyRect}
							drawOver={Boolean(valueBox)}
							onSelect={(refs) => {
								setSelection(refs);
								if (refs.length === 1) anchor.current = refs[0];
							}}
							onDraw={onDraw}
							onMove={onMove}
							onResize={onResize}
							onZoom={setZoom}
							onCursor={setCursor}
						/>
					) : (
						<div className="editor-noref">
							<EmptyState
								icon={<Textbox size={22} />}
								title="This template has no reference image"
								actions={
									templateId && !readOnly ? (
										<Button size="sm" icon={<ImageIcon size={14} />} onClick={chooseSheet} loading={sheetBusy}>
											Add a sheet…
										</Button>
									) : undefined
								}
							>
								{templateId && !readOnly
									? "Add a scan of this sheet to see the fields on it. Fields can also be edited numerically in the panel on the right."
									: "Fields can still be edited numerically in the panel on the right."}
							</EmptyState>
						</div>
					)}
					{statusBar}
				</div>
				<aside className="editor-side" aria-label="Properties and layers">
					<PanelSplit storageKey="crator-drawer-layers-height" initial={280} top={<div className="inspector">{properties}</div>} bottom={layersPanel} />
				</aside>
			</div>
			{testOpen && <TestDialog open onClose={() => setTestOpen(false)} templateId={templateId ?? undefined} draftId={draft?.info.draftId} document={document} />}
			<ShortcutsDialog open={shortcutsOpen} onClose={() => setShortcutsOpen(false)} groups={SHORTCUTS} />
			{document && (
				<LayerColumnsDialog
					open={columnsHelp}
					onClose={() => setColumnsHelp(false)}
					meta={document.crator}
					layers={layers}
					manual={Boolean(layerOrder?.length)}
					rows={columnRows}
					onOrder={
						readOnly
							? undefined
							: () => {
									setColumnsHelp(false);
									setColumnOrderOpen(true);
								}
					}
				/>
			)}
			{document && (
				<ColumnOrderDialog open={columnOrderOpen} onClose={() => setColumnOrderOpen(false)} columns={columnRows} templateName={document.crator.name} place="template" onSave={(rows) => applyColumnOrder(rows)} />
			)}
			<TemplateConflictDialog
				open={conflict !== null}
				conflicts={conflict?.conflicts ?? []}
				theirs={conflict?.theirs ?? []}
				busy={conflictBusy}
				onReload={() => void reloadFromConflict()}
				onOverwrite={() => void overwriteFromConflict()}
				onCancel={() => setConflict(null)}
			/>
		</div>
	);
}

/** A zone's inner boxes moved with it (a handwriting box's values with their own box, a correction window's print boxes). */
function movedValueBoxes(zone: Zone, dx: number, dy: number): Partial<Zone> {
	return movedInnerBoxes(zone, dx, dy);
}

/** A zone resized to ``rect``, but never smaller than the value boxes inside it (they stay inside the zone). */
function aroundValueBoxes(zone: Zone, rect: Rect): Zone["rect"] {
	const boxes = innerBoxes(zone).map((box) => box.rect);
	if (!boxes.length) return rect as Zone["rect"];
	const x0 = Math.min(rect[0], ...boxes.map((box) => box[0]));
	const y0 = Math.min(rect[1], ...boxes.map((box) => box[1]));
	const x1 = Math.max(rect[0] + rect[2], ...boxes.map((box) => box[0] + box[2]));
	const y1 = Math.max(rect[1] + rect[3], ...boxes.map((box) => box[1] + box[3]));
	return [x0, y0, x1 - x0, y1 - y0];
}

/** A side panel change of a zone: a new position (X, Y) moves its value boxes with it, and a new size never
 *  leaves one outside it. */
function withZonePatch(zone: Zone, patch: Partial<Zone>): Zone {
	if (!patch.rect || !innerBoxes(zone).length) return { ...zone, ...patch };
	const moved = { ...zone, ...patch, ...movedValueBoxes(zone, patch.rect[0] - zone.rect[0], patch.rect[1] - zone.rect[1]) };
	return { ...moved, rect: aroundValueBoxes(moved, patch.rect) };
}

/** The part of ``rect`` inside ``outer``, or null when they do not overlap. */
function intersectRect(rect: Rect, outer: Rect): Rect | null {
	const x0 = Math.max(rect[0], outer[0]);
	const y0 = Math.max(rect[1], outer[1]);
	const x1 = Math.min(rect[0] + rect[2], outer[0] + outer[2]);
	const y1 = Math.min(rect[1] + rect[3], outer[1] + outer[3]);
	return x1 > x0 && y1 > y0 ? [x0, y0, x1 - x0, y1 - y0] : null;
}

/** Compact number box for the options bar (applies on Enter or when it loses focus). */
function OptionNumber({ label, value, onChange, disabled }: { label: string; value: number; onChange: (value: number) => void; disabled?: boolean }) {
	const [text, setText] = useState(String(value));
	useEffect(() => setText(String(value)), [value]);
	const apply = () => {
		const parsed = Number(text);
		if (Number.isFinite(parsed) && Math.round(parsed) !== value) onChange(Math.round(parsed));
		else setText(String(value));
	};
	return (
		<label className="ws-num" data-tip={{ X: "Left edge", Y: "Top edge", W: "Width", H: "Height" }[label]} data-tip-desc="Page pixels. Type a value and press Enter." data-tip-side="bottom">
			{label}
			<input
				value={text}
				disabled={disabled}
				inputMode="numeric"
				onChange={(event) => setText(event.target.value)}
				onBlur={apply}
				onKeyDown={(event) => {
					if (event.key === "Enter") {
						apply();
						(event.target as HTMLInputElement).blur();
					}
					if (event.key === "Escape") {
						setText(String(value));
						(event.target as HTMLInputElement).blur();
					}
					if (event.key === "ArrowUp" || event.key === "ArrowDown") {
						event.preventDefault();
						onChange(value + (event.key === "ArrowUp" ? 1 : -1) * (event.shiftKey ? 10 : 1));
					}
				}}
			/>
		</label>
	);
}
