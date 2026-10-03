import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
	ArrowArcLeft,
	ArrowArcRight,
	Barcode,
	CalendarBlank,
	CaretLeft,
	CheckSquare,
	Cursor,
	Flask,
	FloppyDisk,
	GridFour,
	Hash,
	IdentificationCard,
	Image as ImageIcon,
	ListNumbers,
	MagicWand,
	NumberSquareOne,
	QrCode,
	RadioButton,
	Signature,
	TextAa,
	Textbox,
	UploadSimple,
	Warning,
} from "@phosphor-icons/react";
import { errorMessage } from "../api/http";
import { alignDraft, autodetectPage, draftPageUrl, draftReferenceUrl, proposeField, saveDraftTemplate, snapZone, uploadDocument, type AlignMode, type AlignResult, type DraftInfo, type Proposal } from "../api/drawer";
import { getMeta, getTemplate, referenceUrl, saveTemplate, validateTemplate, type BubbleField, type FieldKind, type TemplateDocument, type Zone, type ZoneKind } from "../api/platform";
import { TestDialog } from "../components/TestDialog";
import { navigate } from "../lib/router";
import { useApp } from "../lib/store";
import { Button, EmptyState, IconButton, Notice, Segmented, Spinner, useConfirm } from "../ui";
import { useLeaveGuard } from "../lib/leaveGuard";
import { EditorCanvas, type Selection } from "./EditorCanvas";

/** Share of the smaller rectangle covered by the intersection of two [x, y, w, h] rectangles. */
function overlapShare(a: [number, number, number, number], b: [number, number, number, number]): number {
	const w = Math.min(a[0] + a[2], b[0] + b[2]) - Math.max(a[0], b[0]);
	const h = Math.min(a[1] + a[3], b[1] + b[3]) - Math.max(a[1], b[1]);
	if (w <= 0 || h <= 0) return 0;
	return (w * h) / Math.max(1, Math.min(a[2] * a[3], b[2] * b[3]));
}

/** Same content: an edit that changes nothing is not an undo step. */
function sameDocument(a: TemplateDocument, b: TemplateDocument): boolean {
	return a === b || JSON.stringify(a) === JSON.stringify(b);
}
import { FieldInspector, TemplateSettings, ZoneInspector } from "./Inspector";
import {
	blankDocument,
	clampRect,
	FIELD_TOOLS,
	fieldBounds,
	fieldSummary,
	fitFieldToRect,
	generateLabels,
	kindDefaults,
	newId,
	nextQuestionNumber,
	readingOrder,
	renameAutoZones,
	ZONE_TOOLS,
	type Rect,
	type ToolKind,
} from "./model";

const TOOL_ICONS: Record<string, JSX.Element> = {
	select: <Cursor size={18} />,
	mcq: <ListNumbers size={18} />,
	id: <IdentificationCard size={18} />,
	alpha: <TextAa size={18} />,
	date: <CalendarBlank size={18} />,
	choice: <RadioButton size={18} />,
	matrix: <GridFour size={18} />,
	numeric: <Hash size={18} />,
	truefalse: <CheckSquare size={18} />,
	barcode: <Barcode size={18} />,
	qr: <QrCode size={18} />,
	icr: <NumberSquareOne size={18} />,
	handwriting: <Signature size={18} />,
	image: <ImageIcon size={18} />,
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

type History = { past: TemplateDocument[]; future: TemplateDocument[] };

export function DrawerEditor({ templateId }: { templateId: string | null }) {
	const [draft, setDraft] = useState<{ info: DraftInfo; align: AlignResult } | null>(null);
	if (!templateId && !draft) return <UploadStep onReady={(info, align) => setDraft({ info, align })} />;
	return <Editor templateId={templateId} draft={draft} />;
}

// ------------------------------------------------------------- upload step

function UploadStep({ onReady }: { onReady: (info: DraftInfo, align: AlignResult) => void }) {
	const { toast } = useApp();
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
					<div className="row">
						<IconButton label="Back to templates" onClick={() => navigate("templates")}>
							<CaretLeft size={16} />
						</IconButton>
						<div>
							<h1>Draw a template on a scanned sheet</h1>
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
	const { toast } = useApp();
	const confirm = useConfirm();
	const [document, setDocument] = useState<TemplateDocument | null>(null);
	const [imageUrl, setImageUrl] = useState<string | null>(null);
	const [history, setHistory] = useState<History>({ past: [], future: [] });
	const [selection, setSelection] = useState<Selection>(null);
	const [tool, setTool] = useState<ToolKind>("select");
	const [busyRect, setBusyRect] = useState<Rect | null>(null);
	const [dirty, setDirty] = useState(false);
	const [saving, setSaving] = useState(false);
	const [validation, setValidation] = useState<{ ok: boolean; error?: string; columns?: string[]; questions?: number } | null>(null);
	const [symbologies, setSymbologies] = useState<Record<string, string>>({ any: "Any common barcode" });
	const [loadError, setLoadError] = useState<string | null>(null);
	const [testOpen, setTestOpen] = useState(false);
	const [detecting, setDetecting] = useState(false);
	const [redetecting, setRedetecting] = useState(false);
	const [snapping, setSnapping] = useState(false);
	const [readOnly, setReadOnly] = useState(false);
	const source = useMemo(() => ({ templateId, draftId: draft?.info.draftId ?? null }), [templateId, draft]);

	useEffect(() => {
		getMeta()
			.then((meta) => setSymbologies(meta.symbologies))
			.catch(() => void 0);
		if (templateId) {
			getTemplate(templateId)
				.then((response) => {
					setDocument(response.document);
					setReadOnly(response.summary.builtin);
					setImageUrl(response.summary.hasReference ? referenceUrl(templateId, response.summary.updated) : null);
				})
				.catch((error) => setLoadError(errorMessage(error)));
		} else if (draft) {
			const blank = blankDocument(draft.align.pageDimensions, { markerRatio: draft.align.markerRatio, processing: draft.align.processing, name: draft.info.name.replace(/\.[^.]+$/, "") });
			if (draft.align.preProcessors) blank.preProcessors = draft.align.preProcessors;
			setDocument(blank);
			setImageUrl(draftReferenceUrl(draft.info.draftId, draft.align.version));
			setDirty(true);
		}
	}, [templateId, draft]);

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

	const commit = useCallback(
		(next: TemplateDocument, previous?: TemplateDocument) => {
			if (readOnly) return; // built-ins are read-only: no edits, no "unsaved" state
			const before = previous ?? document!;
			if (sameDocument(next, before)) return; // one undo step per real change
			setHistory((current) => ({ past: [...current.past.slice(-80), before], future: [] }));
			setDocument(next);
			setDirty(true);
		},
		[document, readOnly],
	);

	const update = useCallback(
		(mutator: (meta: TemplateDocument["crator"]) => TemplateDocument["crator"], record = true) => {
			if (!document || readOnly) return;
			const next = { ...document, crator: mutator(document.crator) };
			if (record) commit(next);
			else setDocument(next);
		},
		[document, commit, readOnly],
	);

	const undo = () => {
		if (!history.past.length || !document) return;
		const previous = history.past[history.past.length - 1];
		setHistory({ past: history.past.slice(0, -1), future: [document, ...history.future] });
		setDocument(previous);
		setDirty(true);
	};
	const redo = () => {
		if (!history.future.length || !document) return;
		const next = history.future[0];
		setHistory({ past: [...history.past, document], future: history.future.slice(1) });
		setDocument(next);
		setDirty(true);
	};

	const page = (document?.pageDimensions ?? [1240, 1754]) as [number, number];
	const fields = document?.crator.fields ?? [];
	const zones = document?.crator.zones ?? [];
	const selectedField = selection?.type === "field" ? fields.find((item) => item.id === selection.id) ?? null : null;
	const selectedZone = selection?.type === "zone" ? zones.find((item) => item.id === selection.id) ?? null : null;

	const addFieldFromProposal = (proposal: Proposal | null, kind: FieldKind, rect: Rect) => {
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
			} else if (!field.labels || Array.isArray(field.labels)) {
				field.labels = [DEFAULT_NAMES[kind]];
				field.name = DEFAULT_NAMES[kind];
			}
		} else {
			field.name = DEFAULT_NAMES[kind];
		}
		const taken = new Set(fields.map((item) => item.name));
		let unique = field.name;
		let counter = 2;
		while (taken.has(unique)) unique = `${field.name} ${counter++}`;
		if (unique !== field.name) {
			field.name = unique;
			if (field.join) field.join = { ...field.join, column: unique };
			else if (Array.isArray(field.labels) && field.labels.length === 1) field.labels = [unique];
		}
		update((meta) => ({ ...meta, fields: [...meta.fields, field] }));
		setSelection({ type: "field", id: field.id });
	};

	const onDraw = async (rawRect: Rect) => {
		if (!document || readOnly) return;
		const rect = clampRect(rawRect, page);
		if ((FIELD_TOOLS as Array<{ kind: string }>).some((item) => item.kind === tool)) {
			const kind = tool as FieldKind;
			setBusyRect(rect);
			try {
				const proposal = await proposeField({ ...source, rect, kind, startLabel: nextQuestionNumber(fields) });
				addFieldFromProposal(proposal, kind, rect);
				if (proposal.confidence !== undefined && proposal.confidence < 0.5) toast("info", "Check this block", "Bubble detection was unsure. Adjust rows, columns or spacing if the circles do not line up.");
			} catch {
				addFieldFromProposal(null, kind, rect);
				toast("info", "Bubbles not detected", "A default grid was placed. Set rows, columns and spacing so the circles line up with the sheet.");
			} finally {
				setBusyRect(null);
			}
			return;
		}
		const kind = tool as ZoneKind;
		const zone: Zone & { autoName?: boolean } = { id: newId("z"), kind, name: kind, rect, autoName: true, ...(kind === "icr" ? { boxes: 10, charset: "digits" } : {}), ...(kind === "handwriting" ? { engine: "gemini", outputs: [] } : {}), ...(kind === "barcode" ? { symbology: "any" } : {}) };
		update((meta) => ({ ...meta, zones: renameAutoZones([...meta.zones, zone]) }));
		setSelection({ type: "zone", id: zone.id });
		if (kind === "barcode" || kind === "qr" || kind === "icr") {
			setSnapping(true);
			setBusyRect(rect);
			try {
				const snapped = await snapZone({ ...source, rect, kind });
				setDocument((current) =>
					current
						? {
								...current,
								crator: {
									...current.crator,
									zones: renameAutoZones(
										current.crator.zones.map((item) =>
											item.id === zone.id ? { ...item, rect: snapped.rect ?? item.rect, ...(snapped.value ? { value: snapped.value } : {}), ...(snapped.boxes ? { boxes: snapped.boxes } : {}) } : item,
										),
									),
								},
							}
						: current,
				);
				if (kind !== "icr" && !snapped.value) toast("info", "No code read here yet", "That is fine for blank sheets. On filled sheets the code is read from each scan.");
			} catch {
				/* snapping is a convenience */
			} finally {
				setSnapping(false);
				setBusyRect(null);
			}
		}
	};

	const onTransformItem = (target: NonNullable<Selection>, rawRect: Rect, record: boolean) => {
		if (!document || readOnly) return;
		const rect = clampRect(rawRect, page);
		const mutate = (meta: TemplateDocument["crator"]) => {
			if (target.type === "field") {
				return { ...meta, fields: meta.fields.map((field) => (field.id === target.id ? fitFieldToRect(field, rect) : field)) };
			}
			return { ...meta, zones: renameAutoZones(meta.zones.map((zone) => (zone.id === target.id ? { ...zone, rect } : zone))) };
		};
		if (record) {
			// Record the pre-drag state as the undo point.
			const before = dragStart.current ?? document;
			const next = { ...document, crator: mutate(document.crator) };
			dragStart.current = null;
			setDocument(next);
			if (sameDocument(next, before)) return; // a click on a handle, a nudge against the page edge
			setHistory((current) => ({ past: [...current.past.slice(-80), before], future: [] }));
			setDirty(true);
		} else {
			if (!dragStart.current) dragStart.current = document;
			setDocument({ ...document, crator: mutate(document.crator) });
		}
	};
	const dragStart = useRef<TemplateDocument | null>(null);

	const changeField = (patch: Partial<BubbleField>) => {
		if (!selectedField) return;
		update((meta) => ({ ...meta, fields: meta.fields.map((field) => (field.id === selectedField.id ? { ...field, ...patch } : field)) }));
	};
	const changeZone = (patch: Partial<Zone> & { autoName?: boolean }) => {
		if (!selectedZone) return;
		update((meta) => ({ ...meta, zones: renameAutoZones(meta.zones.map((zone) => (zone.id === selectedZone.id ? { ...zone, ...patch } : zone))) }));
	};
	const removeSelection = () => {
		if (!selection) return;
		update((meta) => ({ ...meta, fields: meta.fields.filter((item) => item.id !== selection.id), zones: renameAutoZones(meta.zones.filter((item) => item.id !== selection.id)) }));
		setSelection(null);
	};
	const duplicateField = () => {
		if (!selectedField) return;
		const [x, y, w, h] = fieldBounds(selectedField);
		const copy: BubbleField = { ...JSON.parse(JSON.stringify(selectedField)), id: newId("f"), name: `${selectedField.name} copy` };
		const [cx, cy] = clampRect([x + w + 20 < page[0] ? x + w + 20 : x, x + w + 20 < page[0] ? y : y + h + 20, w, h], page);
		copy.origin = [cx, cy];
		if (copy.join) copy.join = { ...copy.join, column: copy.name };
		else if (!Array.isArray(copy.labels) && copy.role === "question") {
			const count = copy.axis === "rows" ? copy.rows : copy.cols;
			copy.labels = { ...(copy.labels ?? { prefix: "Q", start: 1 }), start: nextQuestionNumber(fields) };
			copy.name = `Questions ${copy.labels.start}-${copy.labels.start + count - 1}`;
		} else if (Array.isArray(copy.labels)) copy.labels = copy.labels.map((label) => `${label}_2`);
		update((meta) => ({ ...meta, fields: [...meta.fields, copy] }));
		setSelection({ type: "field", id: copy.id });
	};
	const redetect = async () => {
		if (!selectedField) return;
		setRedetecting(true);
		const [x, y, w, h] = fieldBounds(selectedField);
		const pad = Math.max(selectedField.bubble[0], 12);
		try {
			const proposal = await proposeField({ ...source, rect: clampRect([x - pad, y - pad, w + pad * 2, h + pad * 2], page), kind: selectedField.kind });
			changeField({ origin: proposal.origin, bubble: proposal.bubble, rowGap: proposal.rowGap, colGap: proposal.colGap, rows: proposal.rows, cols: proposal.cols });
		} catch (error) {
			toast("error", "Could not snap", errorMessage(error));
		} finally {
			setRedetecting(false);
		}
	};
	const snapSelectedZone = async () => {
		// One read at a time: a second click while it runs is ignored.
		if (!selectedZone || snapping) return;
		setSnapping(true);
		try {
			const snapped = await snapZone({ ...source, rect: selectedZone.rect, kind: selectedZone.kind });
			changeZone({ rect: snapped.rect ?? selectedZone.rect, ...(snapped.value ? { value: snapped.value } : {}), ...(snapped.boxes ? { boxes: snapped.boxes } : {}) });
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
			const result = await autodetectPage(source);
			// Skip detections that mostly overlap something already on the sheet.
			const existing = [...fields.map((field) => fieldBounds(field)), ...zones.map((zone) => zone.rect)];
			const covered = (rect: [number, number, number, number]) => existing.some((other) => overlapShare(rect, other) > 0.4);
			const newFields = result.fields
				.filter((proposal) => !covered(fieldBounds(proposal as BubbleField)))
				.map((proposal) => {
					const field = { ...(proposal as BubbleField), id: newId("f") };
					delete (field as Proposal).confidence;
					delete (field as Proposal).detected;
					return field;
				});
			// Field names must stay unique (a choice field's name is its output column).
			const taken = new Set([...fields.map((field) => field.name.toLowerCase()), ...zones.map((zone) => zone.name.toLowerCase())]);
			for (const field of newFields) {
				const base = field.name.replace(/\s+\d+$/, "");
				let name = field.name;
				let counter = 2;
				while (taken.has(name.toLowerCase())) name = `${base} ${counter++}`;
				field.name = name;
				taken.add(name.toLowerCase());
			}
			const newZones = result.zones.filter((zone) => !covered(zone.rect)).map((zone) => ({ ...zone, id: newId("z"), autoName: true }) as Zone);
			const skipped = result.fields.length + result.zones.length - newFields.length - newZones.length;
			update((meta) => ({ ...meta, fields: [...meta.fields, ...newFields], zones: renameAutoZones([...meta.zones, ...newZones]) }));
			toast(
				"success",
				`Found ${newFields.length} bubble block${newFields.length === 1 ? "" : "s"} and ${newZones.length} code${newZones.length === 1 ? "" : "s"}`,
				`${skipped ? `${skipped} already on the sheet were left as they are. ` : ""}Check names, types and question numbers in the list on the right.`,
			);
		} catch (error) {
			toast("error", "Auto-detect failed", errorMessage(error));
		} finally {
			setDetecting(false);
		}
	};

	const savingRef = useRef(false);
	const save = async () => {
		// One save at a time: repeated Ctrl+S must not create duplicate templates.
		if (!document || savingRef.current) return;
		savingRef.current = true;
		setSaving(true);
		try {
			const ordered = { ...document, crator: { ...document.crator, zones: renameAutoZones(document.crator.zones) } };
			if (!templateId && draft) {
				const response = await saveDraftTemplate(ordered, draft.info.draftId);
				setDirty(false);
				toast("success", "Template saved", response.template.name);
				allowNext();
				navigate(`templates/edit/${response.template.id}`, undefined, true);
			} else if (templateId) {
				const response = await saveTemplate(ordered, templateId);
				setDirty(false);
				toast("success", "Template saved", response.template.name);
			}
		} catch (error) {
			toast("error", "Not saved", errorMessage(error));
		} finally {
			savingRef.current = false;
			setSaving(false);
		}
	};

	// Keyboard shortcuts.
	useEffect(() => {
		const onKey = (event: KeyboardEvent) => {
			// Keys pressed inside a dialog (Test, confirm) belong to the dialog.
			if (window.document.querySelector(".dialog-backdrop")) return;
			const target = event.target as HTMLElement;
			const typing = Boolean(target.closest("input, textarea, select"));
			const mod = event.ctrlKey || event.metaKey;
			if (mod && event.key.toLowerCase() === "s") {
				event.preventDefault();
				if (!readOnly) void save();
				return;
			}
			if (typing) return;
			if (mod && event.key.toLowerCase() === "z") {
				event.preventDefault();
				if (event.shiftKey) redo();
				else undo();
				return;
			}
			if (mod && event.key.toLowerCase() === "y") {
				event.preventDefault();
				redo();
				return;
			}
			if (mod && event.key.toLowerCase() === "d") {
				event.preventDefault();
				duplicateField();
				return;
			}
			if (event.key === "Escape") {
				setTool("select");
				setSelection(null);
				return;
			}
			if ((event.key === "Delete" || event.key === "Backspace") && selection && !readOnly) {
				event.preventDefault();
				removeSelection();
				return;
			}
			if (event.key.startsWith("Arrow") && selection && !readOnly) {
				event.preventDefault();
				const step = event.shiftKey ? 10 : 1;
				const dx = event.key === "ArrowLeft" ? -step : event.key === "ArrowRight" ? step : 0;
				const dy = event.key === "ArrowUp" ? -step : event.key === "ArrowDown" ? step : 0;
				const rect = selection.type === "field" ? (selectedField ? fieldBounds(selectedField) : null) : selectedZone?.rect ?? null;
				if (rect) onTransformItem(selection, [rect[0] + dx, rect[1] + dy, rect[2], rect[3]], true);
				return;
			}
			if (mod || event.altKey) return;
			if (event.key === "v") setTool("select");
			const toolMatch = [...FIELD_TOOLS, ...ZONE_TOOLS].find((item) => item.key === event.key.toLowerCase());
			if (toolMatch && !readOnly) setTool(toolMatch.kind);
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

	const layers = readingOrder(
		[...fields.map((field) => ({ type: "field" as const, id: field.id, rect: fieldBounds(field), name: field.name, detail: fieldSummary(field), kind: field.kind })), ...zones.map((zone) => ({ type: "zone" as const, id: zone.id, rect: zone.rect, name: zone.name, detail: zone.kind, kind: zone.kind }))],
		(item) => item.rect,
	);

	return (
		<div className="page full">
			<div className="topbar">
				<div className="topbar-title">
					<IconButton label="Back to templates" onClick={leave}>
						<CaretLeft size={16} />
					</IconButton>
					<h1 className="truncate">{document.crator.name}</h1>
					{readOnly ? <span className="badge outline">Built-in · read-only</span> : dirty ? <span className="badge review">Unsaved</span> : <span className="badge ok">Saved</span>}
					{validation && !validation.ok && (
						<span className="badge error" title={validation.error}>
							<Warning size={12} weight="fill" /> {validation.error && validation.error.length > 60 ? `${validation.error.slice(0, 60)}…` : validation.error}
						</span>
					)}
					{validation?.ok && (
						<span className="crumb">
							{validation.questions} questions · {validation.columns?.length} columns
						</span>
					)}
				</div>
				<div className="topbar-actions">
					<IconButton label="Undo (Ctrl+Z)" onClick={undo} disabled={!history.past.length}>
						<ArrowArcLeft size={16} />
					</IconButton>
					<IconButton label="Redo (Ctrl+Shift+Z)" onClick={redo} disabled={!history.future.length}>
						<ArrowArcRight size={16} />
					</IconButton>
					<Button size="sm" icon={<MagicWand size={14} />} onClick={autodetect} loading={detecting} disabled={readOnly || !imageUrl}>
						Auto-detect
					</Button>
					<Button size="sm" icon={<Flask size={14} />} onClick={() => setTestOpen(true)} disabled={!validation?.ok}>
						Test
					</Button>
					<Button size="sm" variant="primary" icon={<FloppyDisk size={14} />} onClick={save} loading={saving} disabled={readOnly || !validation?.ok}>
						Save
					</Button>
				</div>
			</div>
			<div className="editor-layout">
				<nav className="tool-rail" aria-label="Drawing tools">
					<button type="button" className="tool-btn" aria-pressed={tool === "select"} onClick={() => setTool("select")} data-tip="Select and move (V)" data-tip-side="right">
						{TOOL_ICONS.select}
					</button>
					<div className="tool-sep">Bubbles</div>
					{FIELD_TOOLS.map((item) => (
						<button key={item.kind} type="button" className="tool-btn" aria-pressed={tool === item.kind} onClick={() => setTool(item.kind)} data-tip={`${item.label} (${item.key.toUpperCase()}): ${item.hint}`} data-tip-side="right" disabled={readOnly}>
							{TOOL_ICONS[item.kind]}
						</button>
					))}
					<div className="tool-sep">Zones</div>
					{ZONE_TOOLS.map((item) => (
						<button key={item.kind} type="button" className="tool-btn" aria-pressed={tool === item.kind} onClick={() => setTool(item.kind)} data-tip={`${item.label} (${item.key.toUpperCase()}): ${item.hint}`} data-tip-side="right" disabled={readOnly}>
							{TOOL_ICONS[item.kind]}
						</button>
					))}
				</nav>
				<div className="editor-center">
					{tool !== "select" && (
						<div className="tool-hint">
							Drag a box around the {[...FIELD_TOOLS, ...ZONE_TOOLS].find((item) => item.kind === tool)?.label.toLowerCase()} area. <kbd>Esc</kbd> to stop.
						</div>
					)}
					{imageUrl ? (
						<EditorCanvas imageUrl={imageUrl} page={page} fields={fields} zones={zones} selection={selection} tool={tool} busyRect={busyRect} onSelect={setSelection} onDraw={onDraw} onTransformItem={onTransformItem} />
					) : (
						<div className="editor-noref">
							<EmptyState icon={<Textbox size={22} />} title="This template has no reference image">
								Fields can still be edited numerically in the panel on the right.
							</EmptyState>
						</div>
					)}
				</div>
				<aside className="inspector">
					{selectedField ? (
						<>
							<div className="inspector-head">
								<h3>{selectedField.name}</h3>
								<span className="xsmall muted">{fieldSummary(selectedField)}</span>
							</div>
							<FieldInspector field={selectedField} others={fields.filter((item) => item.id !== selectedField.id)} onChange={changeField} onDelete={removeSelection} onDuplicate={duplicateField} onRedetect={redetect} redetecting={redetecting} />
						</>
					) : selectedZone ? (
						<>
							<div className="inspector-head">
								<h3>{selectedZone.name}</h3>
								<span className="xsmall muted">{ZONE_TOOLS.find((item) => item.kind === selectedZone.kind)?.label}</span>
							</div>
							<ZoneInspector zone={selectedZone} symbologies={symbologies} onChange={changeZone} onDelete={removeSelection} onSnap={snapSelectedZone} snapping={snapping} />
						</>
					) : (
						<>
							<div className="inspector-head">
								<h3>Template</h3>
							</div>
							<TemplateSettings document={document} onChange={(patch) => update((meta) => ({ ...meta, ...patch }))} />
							<div className="inspector-section">
								<h4>Fields and zones ({layers.length})</h4>
								{layers.length ? (
									<div className="layer-list">
										{layers.map((layer) => (
											<button key={layer.id} type="button" className="layer-item" onClick={() => setSelection({ type: layer.type, id: layer.id })}>
												<span className="layer-icon">{TOOL_ICONS[layer.kind] ?? TOOL_ICONS.mcq}</span>
												<span className="col grow" style={{ gap: 0 }}>
													<span className="truncate">{layer.name}</span>
													<span className="xsmall muted truncate">{layer.detail}</span>
												</span>
											</button>
										))}
									</div>
								) : (
									<p className="small muted">Pick a tool on the left and drag a box over the sheet, or use Auto-detect.</p>
								)}
							</div>
						</>
					)}
				</aside>
			</div>
			{testOpen && <TestDialog open onClose={() => setTestOpen(false)} templateId={templateId ?? undefined} draftId={draft?.info.draftId} document={document} />}
		</div>
	);
}
