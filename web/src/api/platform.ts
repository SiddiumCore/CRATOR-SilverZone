import { storedCardChoice } from "../lib/handwritingCard";
import { ApiError, deleteJson, getJson, sendForm, sendJson, url } from "./http";
import type { FinishState } from "./largeRuns";
import { oneFolderWindow } from "../lib/folderWindow";

// ---------------------------------------------------------------- templates

export type FieldKind = "mcq" | "truefalse" | "integer" | "matrix" | "numeric" | "id" | "alpha" | "date" | "choice" | "grid";
/** "correction": the correction window (SilverZone, ADR-064): where the details are printed; never read, no column. */
export type ZoneKind = "barcode" | "qr" | "icr" | "handwriting" | "image" | "correction";
export type FieldRole = "question" | "identity" | "set" | "info";

export type LabelSpec = { prefix: string; start: number; step?: number; pad?: number; suffix?: string } | string[];

export type BubbleField = {
	id: string;
	kind: FieldKind;
	name: string;
	origin: [number, number];
	bubble: [number, number];
	rows: number;
	cols: number;
	rowGap: number;
	colGap: number;
	axis: "rows" | "cols";
	values: string[] | string[][];
	labels?: LabelSpec;
	multi?: boolean;
	role?: FieldRole;
	required?: boolean;
	/** false = read and written, but unclear, light and double marks are not flagged for review (stored only when off). */
	flagUnclear?: boolean;
	join?: { column?: string; trim?: boolean; blank?: string; multi?: string; literals?: Record<string, string> } | null;
	pattern?: string | null;
	emptyValue?: string;
	confidence?: number;
	detected?: Array<[number, number]>;
	/** Locked in place in the editors (kept in the template). */
	locked?: boolean;
};

export type Zone = {
	id: string;
	kind: ZoneKind;
	name: string;
	rect: [number, number, number, number];
	required?: boolean;
	symbology?: string;
	boxes?: number;
	/** ICR: characters. Handwriting: the kind of text (always on an offline box; optional on one set to AI). */
	charset?: string;
	/** Handwriting, kind "email" or "mobile": flag a reading that is not in that form (stored only when on). */
	check?: boolean;
	engine?: "gemini" | "local";
	/**
	 * Handwriting values. In a box set to AI that holds several values, each value may have its own box
	 * (`rect`, inside the zone: the offline reader reads it, AI the whole zone) and its own kind and check.
	 */
	outputs?: ZoneOutput[];
	value?: string;
	/** Locked in place in the editors (kept in the template). */
	locked?: boolean;
	/** ICR / handwriting: false = read but do not flag unclear text for review. */
	flagUnclear?: boolean;
	/** ICR: the expected value, checked after reading (absent = any value). See ICR_FORMATS in src/generic/fields.py. */
	format?: IcrFormat;
	/** ICR: the value is the same on every sheet of a batch (e.g. the exam date); stored only when true. */
	same?: boolean;
	/** A printed-details zone of a template made before ADR-064 (the agent gives it as a correction window). */
	printed?: boolean;
	/** Correction window: areas inside it not looked at (set in the template file). */
	ignore?: Array<[number, number, number, number]>;
	/** Correction window (ADR-064): where each detail is printed (a name and a box inside the window). */
	printBoxes?: PrintBox[];
	/** Correction window (ADR-066): "Check with AI", a sheet the check finds a mark on is sent to AI for its verdict (stored only when on). */
	ai?: boolean;
};

/** A print box of a correction window: where one detail is printed (src/generic/correction.py). */
export type PrintBox = {
	name: string;
	rect: [number, number, number, number];
	/** Its corrected value (ADR-068, SilverZone): which detail of AI's answer goes into the result column ``column``. Both or neither. */
	detail?: PrintBoxDetail;
	column?: string;
};
/** The details whose corrected value AI reads (src/generic/fields.py PRINT_BOX_DETAILS). */
export const PRINT_BOX_DETAILS = ["name", "class", "section", "subject", "parent"] as const;
export type PrintBoxDetail = (typeof PRINT_BOX_DETAILS)[number];

/** ``label``: printed details, a label printed before the value in its box ("Parent:"), left out of the reading. */
/** ``doNotRead``: "Do not read this value" (ADR-061). */
export type ZoneOutput = { name: string; hint?: string; rect?: [number, number, number, number]; charset?: string; check?: boolean; label?: string; doNotRead?: boolean };

/**
 * "full": every box filled (e.g. a mobile number); date-*: a real calendar date in that order (8 boxes, or 6 with a
 * 2-digit year); "class": one box read as a whole, 1-12 written as 4, 04, 4th, IV or 4A.
 */
export type IcrFormat = "full" | "date-dmy" | "date-mdy" | "date-ymd" | "class";

/** How faint a mark may be and still be read (template setting "Light marks"). */
export type LightMarksLevel = "standard" | "sensitive" | "very-sensitive";
export type SecondMark = "decide" | "ignore" | "strong" | "always";

export type CratorMeta = {
	schema?: number;
	id?: string;
	name: string;
	description?: string;
	source?: string;
	validation?: string;
	builtin?: boolean;
	processing?: { width: number; height: number };
	fields: BubbleField[];
	zones: Zone[];
	groups?: Array<{ column: string; labels: string[] }>;
	columns?: string[];
	/** The Layers list as arranged by dragging (field and zone ids, top first); the result columns follow it.
	 * Without it the list is in page order (src/generic/fields.py layer_order). */
	layerOrder?: string[];
	/** Where CRATOR's own result columns (File, Error, File Path, ...) stand among the template's: template columns
	 * by name, CRATOR's as {fixed: key} (src/generic/result_layout.py). Missing: the usual places. */
	resultLayout?: ResultLayoutItem[];
	/** Other titles for result columns, in the files' header only ({columns: {name: title}, fixed: {key: title}}). */
	resultTitles?: { columns?: Record<string, string>; fixed?: Record<string, string> };
	/** Columns left out of the result files (CSV, Excel and Access), by name and CRATOR's by key. */
	resultHidden?: ResultHidden;
	/** Instructions for AI sent with every sheet's request, for all boxes read with AI (src/generic/fields.py). */
	handwritingInstructions?: string;
	/** Reading settings. `lightMarks` is stored only when not "standard" (src/generic/fields.py). */
	review?: { lowConfidenceMargin?: number; lightMarks?: LightMarksLevel; secondMark?: SecondMark };
	reference?: string;
	/** The scan including the area around the marker frame (zones may lie there). */
	referenceFull?: { file: string; rect: [number, number, number, number] };
	design?: unknown;
};

export type TemplateDocument = {
	pageDimensions: [number, number];
	bubbleDimensions?: [number, number];
	fieldBlocks?: Record<string, unknown>;
	preProcessors: Array<{ name: string; options: Record<string, unknown> }>;
	emptyValue?: string;
	crator: CratorMeta;
	[key: string]: unknown;
};

export type TemplateSummary = {
	locked?: boolean;
	id: string;
	name: string;
	description: string;
	builtin: boolean;
	source: string;
	updated: string;
	pageDimensions: [number, number];
	questions: number;
	fields: number;
	zones: Record<ZoneKind, number>;
	handwritingEngines?: { gemini: number; local: number };
	/** What the run's handwriting choice can read: boxes the offline reader can read, and boxes only AI can (several values in one box). */
	handwritingReaders?: { zones: number; offline: number; aiOnly: Array<{ name: string; values: string[] }> };
	/** Character boxes in the ICR zones (one handwritten character each). */
	icrBoxes?: number;
	/** A correction window set to Check with AI (ADR-066): the Process screen says when a choice leaves corrections to this computer. */
	correctionAi?: boolean;
	columns: number;
	hasThumbnail: boolean;
	hasReference: boolean;
	usesMarkers: boolean;
	hasDesign: boolean;
	problem: string | null;
	lightMarks: LightMarksLevel;
	secondMark: SecondMark;
	/** The template file's revision: a save from the drawer says which one it was read from (older agents: missing). */
	revision?: string;
	/** The revision of the sheet's pictures (null: none); a new sheet may leave the file as it was. */
	pictureRevision?: string | null;
	/** An import that replaced a template of the same name: the folder the previous version was kept in. */
	replaced?: boolean;
	backup?: string;
};

export const listTemplates = () => getJson<{ templates: TemplateSummary[] }>("/api/templates");
export const getTemplate = (id: string) => getJson<{ document: TemplateDocument; summary: TemplateSummary }>(`/api/templates/${encodeURIComponent(id)}`);
export const thumbnailUrl = (id: string, version?: string) => url(`/api/templates/${encodeURIComponent(id)}/thumbnail`, { v: version });
export const referenceUrl = (id: string, version?: string) => url(`/api/templates/${encodeURIComponent(id)}/reference`, { v: version });
export const templateAssetUrl = (id: string, name: string) => url(`/api/templates/${encodeURIComponent(id)}/asset/${encodeURIComponent(name)}`);
export const exportTemplateUrl = (id: string) => url(`/api/templates/${encodeURIComponent(id)}/export`);

/** ``sheet``: a new sheet for the template (api/drawer changeTemplateSheet), kept with this save. ``baseRevision``: the
 * revision the document was read from; a template saved elsewhere since answers 409 ``template_changed``. */
export const saveTemplate = (document: TemplateDocument, id?: string | null, sheet?: string | null, baseRevision?: string | null) =>
	sendJson<{ ok: boolean; template: TemplateSummary }>("/api/templates", { document, id: id || null, ...(sheet ? { sheet } : {}), ...(baseRevision ? { baseRevision } : {}) });
export const validateTemplate = (document: TemplateDocument) =>
	sendJson<{ ok: boolean; error?: string; columns?: string[]; questions?: number; identity?: string[]; pageDimensions?: [number, number] }>("/api/templates/validate", { document });
export const duplicateTemplate = (id: string, name?: string) =>
	sendJson<{ ok: boolean; template: TemplateSummary }>(`/api/templates/${encodeURIComponent(id)}/duplicate`, { name: name || null });
export const deleteTemplate = (id: string) => deleteJson<{ ok: boolean }>(`/api/templates/${encodeURIComponent(id)}`);
/** ``onExisting``: "keep" (a new template, as before), "ask" (409 ``template_exists`` when its name is taken) or
 * "replace" (in place of ``replaceId``, keeping its id; the previous version goes to template-backups). */
export function importTemplate(file: File, onExisting: "keep" | "ask" | "replace" = "keep", replaceId?: string) {
	const form = new FormData();
	form.append("file", file);
	form.append("onExisting", onExisting);
	if (replaceId) form.append("replaceId", replaceId);
	return sendForm<{ ok: boolean; template: TemplateSummary }>("/api/templates/import", form);
}
export function uploadTemplateAsset(id: string, name: string, file: Blob) {
	const form = new FormData();
	form.append("name", name);
	form.append("file", file, name);
	return sendForm<{ ok: boolean; name: string }>(`/api/templates/${encodeURIComponent(id)}/assets`, form);
}
export const openUserTemplatesFolder = () => sendJson<{ ok: boolean; path: string }>("/api/templates/open-user-folder", {});

export type MetaInfo = {
	bubbleKinds: FieldKind[];
	kindPresets: Record<FieldKind, Partial<BubbleField>>;
	symbologies: Record<string, string>;
	userTemplatesDir: string;
	platform: string;
};
export const getMeta = () => getJson<MetaInfo>("/api/meta");

// ------------------------------------------------------------ quick test

export type OverlayItem = { label: string; column: string; bubbles: Array<{ value: string; x: number; y: number }> };
export type OverlayField = {
	id: string;
	name: string;
	kind: FieldKind;
	role?: FieldRole;
	multi: boolean;
	joined: boolean;
	column: string | null;
	bubble: [number, number];
	rect: [number, number, number, number];
	items: OverlayItem[];
};
/** `printed`: a printed-details zone (src/generic/printed_check.py), drawn as a problem on a sheet a student wrote on. */
export type OverlayZone = { id: string; kind: ZoneKind; name: string; rect: [number, number, number, number]; columns: string[]; printed?: boolean };
export type Overlay = { fields: OverlayField[]; zones: OverlayZone[] };

export type Issue = { col: string; code: string; msg: string };

export type TestSheet = {
	file: string;
	path: string;
	status: "ok" | "review" | "error";
	issues: Issue[];
	values: Record<string, string>;
	marked: Record<string, string>;
	stats: Record<string, [number, number, number]>;
	zones: Record<string, { v?: string; fmt?: string; ok?: boolean; low?: boolean }>;
	timing: Record<string, number>;
	aligned: boolean;
	image?: string;
	imageSize?: [number, number];
	imageError?: string;
	/** Why AI could not read this sample's handwriting. */
	hwError?: string;
};
/** How a test read the handwriting (src/generic/review.py read_test_handwriting); null without handwriting boxes. */
export type TestHandwriting = {
	/** The Process screen's choice the test followed ("ai": an older agent's AI choice). */
	reader: "template" | "local" | "off" | "ai";
	/** Boxes read offline / with AI, and boxes left blank (several values in one box, read offline). */
	offline: string[];
	ai: string[];
	skipped: string[];
	/** Boxes set to AI that were read offline (Offline only, or no AI key). Missing from older agents. */
	aiReadOffline?: string[];
	/** Sample sheets AI could not read, and the first reason. */
	failed: number;
	error: string | null;
	/** As set in the template, but no AI key is set up: the boxes set to AI were read offline or left blank. */
	noKey: boolean;
};
export type TestResult = {
	pageDimensions: [number, number];
	extent?: [number, number, number, number];
	columns: string[];
	overlay: Overlay;
	sheets: TestSheet[];
	lowConfidenceMargin?: number;
	lightMarks?: LightMarksLevel;
	secondMark?: SecondMark;
	handwriting?: TestHandwriting | null;
};

export const sampleFiles = (inputDir: string, count = 5, spread = true) =>
	sendJson<{ total: number; paths: string[] }>("/api/files/sample", { inputDir, count, spread });
export type Calibration = { dx: number; dy: number; lowConfidenceMargin?: number; lightMarks?: LightMarksLevel; secondMark?: SecondMark };
export const testTemplate = (body: { templateId?: string; draftId?: string; document?: TemplateDocument; paths?: string[]; inputDir?: string; count?: number; markerData?: string; calibration?: Calibration | null; handwritingEngine?: "template" | "local" | "off" }) =>
	sendJson<TestResult>("/api/templates/test", body);
export const autoCalibrate = (body: { templateId: string; paths: string[]; calibration?: Calibration | null }) =>
	sendJson<{ dx: number; dy: number; gain: number; aligned: boolean; atLimit: boolean; sheets: number }>("/api/templates/calibrate/auto", body);
export const saveCalibration = (templateId: string, calibration: Calibration) =>
	sendJson<{ ok: boolean; template: TemplateSummary; copied: boolean }>(`/api/templates/${encodeURIComponent(templateId)}/calibrate`, calibration);

// ------------------------------------------------------------------ results

/** A run's Google batch (AI at half price; owner, 9 November 2026): every sheet's boxes set to AI go to
 * Google, which answers later; the agent checks every 30 seconds while Google reads, every 2 minutes after
 * half an hour (agent/ai_batches.py). */
export type AiBatch = {
	id: string;
	/** packing: the sheets are being cut and packed; sending: uploading, or Google's queue is full (`full`);
	 * waiting: Google is reading; reading: CRATOR is laying the answers over the readings (or reading
	 * now, at full price, what Google did not answer); finishing: writing the result files; done; cancelled;
	 * nothing: no sheet had a value to read; error: stopped, `message` says why (Try again). */
	state: "packing" | "sending" | "waiting" | "reading" | "finishing" | "done" | "cancelled" | "nothing" | "error";
	message: string;
	created: string;
	sent?: string | null;
	finished?: string | null;
	origin?: "process" | "results";
	sheets: number;
	notSent: number;
	/** Correction windows sent to AI (ADR-066), counted apart from the sheets; missing when none. */
	checks?: number;
	checksNotSent?: number;
	/** Their corrected values (ADR-068): requests made for the windows AI marked, in a second round; missing when the
	 * template names no value column. */
	values?: number;
	/** "now" (ADR-068): a run read with AI while reading; its windows (then their values) are read at once, not at Google.
	 * "failed" (ADR-071): only the sheets the run's finished batch could not read, read at once. */
	mode?: "now" | "failed";
	/** A finished (done) batch's sheets AI could not read (ADR-071): how many, and about what reading them at once costs.
	 * Missing when there are none (and from older agents). */
	failedRead?: { sheets: number; costUsd: number; costInr: number };
	/** ADR-070: the batch of a corrections-only template (no handwriting box): correction windows only, no sheet of boxes;
	 * the screens count and name windows. Missing for every other batch. */
	windowsOnly?: boolean;
	parts: number;
	partsDone: number;
	packed?: { done: number; total: number } | null;
	/** What is happening now: "send", bytes uploaded of the parts in flight (and how many are uploading or
	 * starting at Google); "now", sheets read at the full price. */
	progress?: { what: "send" | "upload" | "now"; part?: number; done: number; total: number; uploading?: number; starting?: number } | null;
	/** Where the sheets are (owner: "how much is done and how much is left"): sent to Google, read by Google,
	 * in (laid over the readings); and the parts at each step. Missing from earlier agents. */
	stages?: AiBatchStages;
	/** Google's state of the parts it is reading: PENDING, RUNNING. */
	google: string[];
	googleCounts: { requests?: number; done?: number; failed?: number; waiting?: number };
	full: boolean;
	/** Seconds since 1970 (the agent's clock). */
	lastChecked: number | null;
	nextCheck: number | null;
	checkEvery: number;
	checking: boolean;
	result: {
		sheets: number;
		values: number;
		skipped: number;
		now: number;
		failed: number;
		notSent: number;
		costUsd: number;
		tokens: { batchIn: number; batchOut: number; nowIn: number; nowOut: number };
		notes: string[];
		/** Correction windows AI decided (ADR-066): laid over, of them with a correction, read at once, with no answer. */
		checks?: number;
		checksMarked?: number;
		checksNow?: number;
		checksFailed?: number;
		checksSkipped?: number;
		/** Their corrected values (ADR-068): sheets laid over, of them with none of the five corrected, with a value not
		 * read for sure (named in Handwriting To Check), read at once, with no answer. */
		valueSheets?: number;
		valuesNone?: number;
		valuesUnclear?: number;
		valuesNow?: number;
		valuesFailed?: number;
		valuesSkipped?: number;
	} | null;
	filesWritten: boolean;
	warnings: string[];
	cancelRequested: boolean;
};

/** What AI already read in a run (ADR-071, src/generic/ai_resend.py): a Google batch (or a run's correction windows read at
 * once, mode "now"), the unsure sheets read at once, the boxes set to AI read by a reading. Times are ISO texts; a cost
 * CRATOR did not record is `estimated` (one request a sheet at the full price). `words`: the agent's sentence. */
export type AiDone = {
	batch?: {
		when: string | null; sheets: number; windows: number; values: number; failed: number; readNow: number; costUsd: number; costInr: number; mode: "batch" | "now"; cancelled: boolean;
		/** Batches of the run sent before this one (a confirmed re-send): their money was spent too. */
		earlier?: Array<{ when: string | null; sheets: number; windows?: number; costUsd: number; costInr: number; mode?: "batch" | "now"; cancelled?: boolean }>;
		/** The latest batch, sent again, read nothing (cancelled before any answer): this one is the last that read. */
		noAnswer?: { when: string | null; cancelled: boolean };
	};
	unsure?: { when: string | null; sheets: number; costUsd: number; costInr: number; estimated: true };
	reading?: { when: string | null; sheets: number; boxes: string[]; costUsd: number; costInr: number; estimated: true };
	words: string;
};

/** What a send to AI would ask again (GET /api/runs/ai-resend, ADR-071): read before the screen asks. */
export type AiResendWhat = "batch" | "unsure" | "template";
export type AiResendPlan = { what: AiResendWhat; already: AiDone | null; sheets: number; windows: number; costUsd: number; costInr: number };

export type AiBatchStages = {
	total: number;
	sent: number;
	read: number;
	in: number;
	partsSent: number;
	partsAtGoogle: number;
	partsIn: number;
	partsToSend: number;
	/** The correction windows sent to AI (ADR-066): total, sent, read by Google, in. */
	checks?: { total: number; sent: number; read: number; in: number };
	/** Their corrected values (ADR-068), the second round: total so far, sent, read, in; ``waiting``: windows whose
	 * verdicts are not in yet (the round may still grow). */
	values?: { total: number; sent: number; read: number; in: number; waiting: boolean };
};

/** The states in which a batch still waits for something. */
export const AI_BATCH_ACTIVE: ReadonlyArray<AiBatch["state"]> = ["packing", "sending", "waiting", "reading", "finishing", "error"];
export const aiBatchActive = (batch: AiBatch | null | undefined): boolean => Boolean(batch && AI_BATCH_ACTIVE.includes(batch.state));

export type RunEntry = {
	dir: string;
	name: string;
	/** The batch's own name, typed on the Process or Results screen ("" or missing: none). */
	label?: string;
	/** Its Google batch, waiting or finished (older agents: missing). */
	aiBatch?: AiBatch | null;
	template: string;
	templateId: string;
	created: string;
	/** null while not known: a batch not shown since the agent started whose record was held (shown as "-"). */
	counts: { total: number | null; ok: number | null; review: number | null; error: number | null };
	rate: number | null;
	inputDir: string;
	evaluated: boolean;
};

export type RunSummary = {
	sealFailure?: string | null;
	sealPending?: boolean;
	dir: string;
	summary: {
		created: string;
		finished: string;
		inputDir: string;
		outputDir: string;
		templateName: string;
		templateId: string;
		columns: string[];
		pageDimensions: [number, number];
		counts: { total: number; ok: number; review: number; error: number };
		workers?: { processes: number; threadsPerProcess: number; threads?: number };
		seconds: number;
		sheetsPerMinute: number | null;
		/** The columns' order was saved on the Results screen: the review grid shows them in that order too. */
		columnsOrdered?: boolean;
		/** The handwriting and boxed-character columns (Handwriting To Check lists those still flagged). */
		handwritingColumns?: string[];
		/** The printed-details columns (with any, the result files have a Correction column). */
		printedColumns?: string[];
		/** Values set "Do not read this value" in the template: blank on every sheet, shown as not read (ADR-061). */
		notReadColumns?: string[];
		/** In-house: the questions read both the ordinary way and by the marking rules (Second mark "Decide"). */
		intelligenceColumns?: string[];
		/** The Intelligence switch: the review, the status and grading use the rules' answers. */
		intelligenceOn?: boolean;
		/** The batch's own name (the folder keeps its name). */
		label?: string;
	};
	statusCounts: { ok: number; review: number; error: number };
	issueCounts: Record<string, number>;
	reviewedCount: number;
	pageDimensions: [number, number];
	/** Page-px area the review shows: the marker frame plus zones outside it. */
	viewExtent?: [number, number, number, number];
	overlay: Overlay;
	questions: Array<{ column: string; field: string; kind: string; options: string[]; multi: boolean }>;
	identityColumns: string[];
	setColumns: string[];
	infoColumns: string[];
	handwritingZones: Zone[];
	/** Which handwriting command the screen offers; null when the run's template reads no handwriting. */
	handwriting?: RunHandwriting | null;
	/** Its Google batch (AI at half price): waiting, finished, or null (older agents: missing). */
	aiBatch?: AiBatch | null;
	/** Its Google batch's state could not be read just now (aiBatch null): the screen asks for it again. */
	aiBatchUnread?: boolean;
	/** What AI already read in this run (ADR-071): null when nothing (older agents: missing). */
	aiDone?: AiDone | null;
	/** Every column of the result files in order, CRATOR's own among the template's (older agents: missing). */
	resultColumns?: ResultColumn[];
	files: Record<string, string>;
	/** How its result files were last written: a failed or interrupted finish names its step (ADR-056; older agents: missing). */
	finish?: FinishState;
	/** What the batch's result files do not show yet (review F1): Save result files writes them. */
	filesBehind?: { what: string[]; since?: string | null } | null;
	evaluation: { updated: number } | null;
	/** The batch's list is being prepared on this computer (ADR-056 stage 2): how far it got; the counts are null meanwhile. */
	preparing?: import("./resultsList").ListProgress | null;
	/** The version of the list the counts are from (null while it is prepared). */
	version?: number | null;
	/** Sheets in the batch's list. */
	total?: number;
	/** Every column's longest value in the batch, and per kind of status cell the sheet with the most issues (column widths). */
	widths?: Record<string, number>;
	sizers?: SheetRow[];
	/** The list could not be kept on this computer's disk (full, read-only): said once. */
	indexNote?: string | null;
};

/** A column of the result files: a template column (``fixed`` null) or one of CRATOR's own, by key
 * ("file", "error", "status", "notes", "folder", "path", "check"; src/generic/result_layout.py). ``name``: its own
 * name (CRATOR's: the usual title); ``title``: what the files call it (another title when it was renamed). */
export type ResultColumn = { name: string; title?: string; fixed: string | null; hidden?: boolean; toCheck?: boolean };
/* ``toCheck``: a handwriting or boxed-character column, whose unsure values Handwriting To Check lists (when the column
 * is in the files). */
/** Columns left out of the result files: template columns by name, CRATOR's by key (src/generic/result_layout.py). */
export type ResultHidden = { columns?: string[]; fixed?: string[] };
/** How the agent takes a column in a saved order: a template column by name, one of CRATOR's as {fixed}. */
export type ResultLayoutItem = string | { fixed: string };

/** Sheet counts leave out sheets the run could not read (reading their handwriting cannot help). */
export type RunHandwriting = {
	/** Handwriting boxes of the run's template its default reader reads (0: that reader can read none). */
	zones: number;
	engines: Array<"local" | "gemini">;
	/** The default reader of a reading started here: offline, or each box as set in the template ("ai": an older agent, after a reading with AI). Missing from older agents. */
	reader?: "local" | "template" | "ai";
	/** The boxes set to AI in the template. Missing from older agents. */
	aiBoxes?: string[];
	/** Every handwriting box of the template, and those the offline reader can read. */
	total?: number;
	offline?: number;
	/** Boxes only AI can read (several values in one box). */
	aiOnly?: Array<{ name: string; values: string[] }>;
	/** A reading pass has finished (handwriting.jsonl has rows). */
	read: boolean;
	/** Rows in handwriting.jsonl. */
	sheets: number;
	/** Sheets whose handwriting was read. */
	done: number;
	/** Sheets whose handwriting failed although the sheet itself was read: a retry can help. */
	failed: number;
	/** Sheets a reading that stopped part-way did not reach. */
	missing: number;
	/** Sheets read by a reading that stopped part-way: their values are not in the results yet. */
	unsaved: number;
	updated: number | null;
	/** What processing (or the last reading chosen here) chose: "template", "local" (Offline only), "off" ("ai": round 4); null for runs from before the choice. */
	choice?: "template" | "local" | "off" | "ai" | null;
	/** Boxes that reading left blank because only AI can read them (several values in one box). */
	skipped?: string[];
	/** Currently unresolved offline handwriting values that AI can be explicitly asked to reread. */
	unsureBoxes?: number;
	unsureSheets?: number;
};

export type SheetRow = {
	i: number;
	file: string;
	rel: string;
	folder: string;
	status: "ok" | "review" | "error";
	issues: Issue[];
	edited: string[];
	verified: boolean;
	values: Record<string, string>;
	/** Printed details not checked on this sheet (Handwriting Off, not aligned): its Correction is blank. */
	printedUnchecked?: boolean;
};

export type SheetDetail = SheetRow & {
	path: string;
	marked: Record<string, string>;
	stats: Record<string, [number, number, number]>;
	zones: Record<string, { v?: string; fmt?: string; ok?: boolean; low?: boolean }>;
	light: string[];
	aligned: boolean;
	/** Scanned upside down: read, and shown, upright (ADR-063). */
	turned?: boolean;
	hwError?: string | null;
	/** A value AI gave that was laid over tidied or with a letter settled by another value: AI's own reading (ADR-062). */
	aiRead?: Record<string, string>;
};

export const listRuns = () => getJson<{ runs: RunEntry[] }>("/api/runs");
/** ``pick``: the folder window chooses the folder (one at a time: lib/folderWindow). */
export const openRun = (body: { dir?: string; pick?: boolean }) => {
	const request = () => sendJson<{ ok: boolean; dir: string; summary: RunSummary["summary"] }>("/api/runs/open", body);
	return body.pick ? oneFolderWindow(request) : request();
};
export const forgetRun = (dir: string) => sendJson<{ ok: boolean }>("/api/runs/forget", { dir });
/** Name a batch ("" removes the name); the folder and the result files keep theirs. */
export const setRunLabel = (dir: string, label: string) => sendJson<{ ok: boolean; label: string }>("/api/runs/label", { dir, label });
/** Send a processed batch to AI in a Google batch (half price; the answers come later). `resend`: the person confirmed
 * sending a run that already has AI's answers again; `failed`: only the sheets its finished batch could not read, at once
 * (ADR-071). Without them the request is as before. */
export const startAiBatch = (dir: string, infoThreads = 8, formats: string[] = ["csv", "xlsx"], extra?: { resend?: true; failed?: true }) =>
	sendJson<{ batch: AiBatch | null }>("/api/runs/ai-batch", { dir, infoThreads, formats, ...(extra ?? {}) });
/** What a send would ask AI again, and about what it costs (reads only; ADR-071). */
export const getAiResend = (dir: string, what: AiResendWhat) => getJson<AiResendPlan>("/api/runs/ai-resend", { dir, what });
export const getAiBatch = (dir: string) => getJson<{ batch: AiBatch | null }>("/api/runs/ai-batch", { dir });
/** Check now: this batch at Google, or every waiting batch (no `dir`). */
export const checkAiBatch = (dir?: string) => sendJson<{ checking: number; batch: AiBatch | null }>("/api/runs/ai-batch/check", dir ? { dir } : {});
export const cancelAiBatch = (dir: string) => sendJson<{ batch: AiBatch | null }>("/api/runs/ai-batch/cancel", { dir });
/** The batches still waiting for Google (the Results list follows them). */
export const listAiBatches = () => getJson<{ batches: Array<{ dir: string; batch: AiBatch }> }>("/api/ai-batches");
/** What an output folder already holds (before processing into it), and a free folder beside it. */
export type FolderResults = {
	exists: boolean;
	sheets?: number;
	corrected?: number;
	verified?: number;
	graded?: boolean;
	/** The scans folder those results came from, when, with which template (older agents: missing). */
	inputDir?: string;
	created?: string | null;
	templateName?: string;
	/** "<folder> (2)", "(3)" ...: the first folder beside it that does not exist yet. */
	suggestion?: string | null;
	/** A batch in an output folder (/api/batches/plan): the copy's name, "E2_E4_M3_M5 (2)". */
	suggestionName?: string;
	/** Only its result files are there (its Batches folder is gone): nothing more is known about it. */
	filesOnly?: boolean;
};
export const peekRun = (dir: string) => getJson<FolderResults>("/api/runs/peek", { dir });

/** The batch a scans folder makes in an output folder (SilverZone; agents with "bundleLayout"). */
export type BatchPlan = {
	/** "E2-E4_M3": its bundles; null when a folder stops it (`problem`). */
	name: string | null;
	problem: string | null;
	/** null: not counted with the plan (GET /api/batches/count counts them, ADR-056). */
	sheets: number | null;
	bundles: Array<{ folder: string; subject: string; number: number }>;
	/** With an output folder: the batch's record folder (<output>/Batches/<name>), the Compressed Files folder... */
	dir?: string;
	compressDir?: string;
	batchesDir?: string;
	/** ...and what is already there under that name. */
	existing?: FolderResults;
	/** Why the output folder cannot be one (one of CRATOR's own folders: .crator.prev, CSV, Batches ...), or null. */
	outputProblem?: string | null;
};
/** Whether the first sheets of the scans folder look like the template, as the run will judge them (agents with
 * "formLook"). `looking`: ask again; `naming`: said already, and the templates they do look like (`named`) may follow. */
export type FormLook = {
	state: "looking" | "done";
	/** other: the sheets do not fit; some: those of `folders` do not (the counts are theirs); unknown: nothing to say. */
	verdict?: "fits" | "other" | "some" | "unknown";
	looked?: number;
	errors?: number;
	/** Of `errors`: the template's corner marks were not found. */
	noMarks?: number;
	/** Sheets that would be read, though their print hardly looks like the template's. */
	unsure?: number;
	folders?: string[];
	named?: Array<{ id: string; name: string }>;
	naming?: boolean;
};
export const lookAtForms = (input: string, template: string) => getJson<FormLook>("/api/batches/form", { input, template });
export const planBatch = (input: string, output?: string | null) =>
	getJson<BatchPlan>("/api/batches/plan", output ? { input, output } : { input });
export const runSummary = (dir: string) => getJson<RunSummary>("/api/runs/summary", { dir });
export const runSheets = (dir: string, params: { status?: string; issue?: string; q?: string; offset?: number; limit?: number; columns?: string } = {}) =>
	getJson<{ total: number; offset: number; columns: string[]; sheets: SheetRow[] }>("/api/runs/sheets", { dir, ...params });
export const runSheet = (dir: string, i: number) => getJson<SheetDetail>("/api/runs/sheet", { dir, i });
/** `extent`: render the run's view extent (frame plus zones outside it) instead of the frame only. */
export const sheetImageUrl = (dir: string, i: number, width = 1240, aligned = true, version = 0, extent = false) =>
	url("/api/runs/sheet/image", { dir, i, w: width, aligned: aligned ? 1 : 0, v: version, extent: extent ? 1 : undefined });

/** Counts the review screen shows; every edit answer carries them (no summary reload per edit). */
export type RunCounts = { statusCounts: RunSummary["statusCounts"]; issueCounts: Record<string, number>; reviewedCount: number };
/** `sheet` null (`listChanged`): the correction IS saved, but the list was not updated with it in the answer (the agent
 * folds it in or prepares the list again): the screen reads the sheet and the list again. */
export type SheetEditResult = Partial<RunCounts> & { ok: boolean; sheet: SheetRow | null; listChanged?: boolean };
export const editSheet = (dir: string, i: number, values: Record<string, string>, verified?: boolean) =>
	sendJson<SheetEditResult>("/api/runs/sheet/edit", { dir, i, values, verified });

/** A review filter as the sheet list uses it (status list, issue codes, search text). */
export type SheetFilter = { status?: string; issue?: string; q?: string };
/** Sheets a bulk request acts on: listed sheet numbers, or every sheet matching a filter (resolved by the agent). */
export type SheetSelection = { items: number[] } | { filter: SheetFilter };
export type BulkAction = "verify" | "unverify" | "set" | "revert";
export type BulkResult = RunCounts & {
	ok: boolean;
	action: BulkAction | "undo";
	/** Sheets the request named. */
	matched: number;
	/** Sheets whose record actually changed (the rest already were that way). */
	changed: number;
	/** Pass back with action "undo" to put the change back; null when nothing changed. */
	undo: string | null;
};
export const bulkEditSheets = (dir: string, selection: SheetSelection, action: BulkAction, values?: Record<string, string>) =>
	sendJson<BulkResult>("/api/runs/sheets/bulk", { dir, action, ...selection, ...(values ? { values } : {}) });
export const undoBulkEdit = (dir: string, token: string) => sendJson<BulkResult>("/api/runs/sheets/bulk", { dir, action: "undo", undo: token });
export const exportSelectedSheets = (dir: string, selection: SheetSelection) =>
	sendJson<{ ok: boolean; count: number; name: string; files: { csv: string; xlsx: string } }>("/api/runs/export-selected", { dir, ...selection });
export const runSheetFiles = (dir: string, filter: SheetFilter) =>
	getJson<{ total: number; items: number[]; files: string[] }>("/api/runs/sheets/files", { dir, ...filter });
/** What a rebuild of the result files reports besides the files: why the Access database was not created. */
export type OutputNotes = {
	/** The reason, or null when Access was not asked for or was created. */
	accessWarning: string | null;
	/** "Access database was not created: …", as the finished-run panel words it. */
	warnings: string[];
};
export const exportRun = (dir: string, formats: string[]) => sendJson<{ ok: boolean; files: Record<string, unknown> } & OutputNotes>("/api/runs/export", { dir, formats });
/** A new order of the batch's result columns; ``template`` also saves it as the template's order. With
 * ``layout`` (agents that send ``resultColumns``) CRATOR's own columns move too, and ``titles`` rename columns in
 * the files ({columns: {name: title}, fixed: {key: title}}; all of them: one left out gets its name back); ``hidden``
 * leaves columns out of the files. ``background``: the order is saved at once and the files are written by a job
 * (``job``, followed with lib/finishJob.ts followFilesJob; ADR-056, ADR-058). */
export const orderRunColumns = (
	dir: string,
	columns: string[],
	template: boolean,
	layout?: ResultLayoutItem[],
	titles?: { columns?: Record<string, string>; fixed?: Record<string, string> },
	hidden?: ResultHidden,
	background = false,
) =>
	sendJson<{ ok: boolean; columns: string[]; template: { saved: boolean; name?: string; reason?: string }; files: Record<string, unknown>; job?: Job | null; busy?: string } & OutputNotes>(
		"/api/runs/columns",
		{ ...(layout ? { dir, columns, template, layout, titles: titles ?? {}, ...(hidden ? { hidden } : {}) } : { dir, columns, template }), ...(background ? { background } : {}) },
	);
/** The batch's columns as its template arranges them now (Column order, "Use the template's order"); reads only. */
export const runTemplateColumns = (dir: string) =>
	getJson<{ template: { id: string; name: string } | null; reason?: string; rows: ResultColumn[]; differs: boolean }>("/api/runs/template-columns", { dir });
/** The Results screen's Intelligence switch (in-house): which reading the review, the status, grading and
 * the result files use. The files are written again; ``fileWarnings`` names one open in another program. */
/** The Intelligence switch; the result files in the reading chosen are written by a job with progress (`job`, followed
 * with lib/finishJob.ts followFilesJob, as Save order; ADR-056). An older agent writes them in the request (`files`). */
export const setRunIntelligence = (dir: string, on: boolean) =>
	sendJson<{ ok: boolean; on: boolean; job?: { id: string }; files?: Record<string, unknown>; fileWarnings?: string[] } & Partial<OutputNotes>>("/api/runs/intelligence", { dir, on, background: true });
export type Reading = "intelligent" | "standard";
/** "Save readings" (in-house): the whole batch in the readings and file types ticked, as new files in the results folder. */
export const exportRunReadings = (dir: string, readings: Reading[], formats: Array<"xlsx" | "csv">) =>
	sendJson<{ ok: boolean; files: string[]; names: string[] }>("/api/runs/export-readings", { dir, readings, formats });
export const openRunPath = (dir: string, which: "folder" | "csv" | "xlsx" | "accdb" | "pdf" | "sheet", extra: { i?: number; file?: string } = {}) =>
	sendJson<{ ok: boolean; path: string }>("/api/runs/open-path", { dir, which, ...extra });
/** `again`: read every sheet, not only the ones not read yet or that failed. */
/** `engine`: read offline or with AI (it becomes the batch's reader); omitted = the batch's reader. */
/** `engine`: "template" reads each box as set in the template (the boxes set to AI with AI), "local" everything offline; none = the batch's reader. */
/** `resend`: the person confirmed asking AI again about sheets that already have its answers (ADR-071). */
export const startRunHandwriting = (dir: string, infoThreads = 8, formats: string[] = ["csv", "xlsx"], again = false, engine?: "local" | "template" | "ai-unsure", resend = false) =>
	sendJson<Job>("/api/runs/handwriting", { dir, infoThreads, formats, ...(again ? { again: true } : {}), ...(engine ? { engine } : {}), handwritingDevice: storedCardChoice(), ...(resend ? { resend: true } : {}) });
/** The handwriting reading running for a results folder (the review screen follows it when it opens), or null. */
export const runHandwritingJob = (dir: string) => getJson<{ job: Job | null }>("/api/runs/handwriting/job", { dir });
/** `result` of a finished handwriting job. `kept`: sheets that kept their earlier values because reading them again failed. */
export type HandwritingJobResult = ({ files: Record<string, unknown>; kept: number } & OutputNotes) | { cancelled: true };

// --------------------------------------------------------------------- jobs

export type Job = {
	id: string;
	kind: string;
	label: string;
	state: "queued" | "running" | "done" | "error" | "cancelled";
	progress: { done: number; total: number };
	message: string;
	result: any;
	error: string | null;
	started: number;
	finished: number | null;
};
export const getJob = (id: string) => getJson<Job>(`/api/jobs/${id}`);

/**
 * getJob for a screen following a job: a moment without an answer (the agent busy, reconnecting)
 * is retried for up to a minute instead of losing the job, which left "Grading…" or "Page N of M"
 * on screen with its button disabled (inspection W3). A job the agent no longer knows (404) is not retried.
 */
export async function getJobPatiently(id: string): Promise<Job> {
	const deadline = Date.now() + 60000;
	let pause = 500;
	for (;;) {
		try {
			return await getJob(id);
		} catch (error) {
			const transient = !(error instanceof ApiError) || error.status >= 500 || error.status === 408 || error.status === 429;
			if (!transient || Date.now() + pause > deadline) throw error;
			await new Promise((resolve) => window.setTimeout(resolve, pause));
			pause = Math.min(pause * 2, 4000);
		}
	}
}
export const cancelJob = (id: string) => sendJson<Job>(`/api/jobs/${id}/cancel`, {});

export async function waitForJob(id: string, onUpdate?: (job: Job) => void, intervalMs = 600): Promise<Job> {
	for (;;) {
		const job = await getJobPatiently(id);
		onUpdate?.(job);
		if (job.state !== "running" && job.state !== "queued") return job;
		await new Promise((resolve) => window.setTimeout(resolve, intervalMs));
	}
}

/** waitForJob for a screen that can close first: resolves null once `stopped()` is true (the job itself keeps running). */
export async function followJob(id: string, onUpdate: (job: Job) => void, intervalMs: number, stopped: () => boolean): Promise<Job | null> {
	for (;;) {
		if (stopped()) return null;
		const job = await getJobPatiently(id);
		if (stopped()) return null;
		onUpdate(job);
		if (job.state !== "running" && job.state !== "queued") return job;
		await new Promise((resolve) => window.setTimeout(resolve, intervalMs));
	}
}

/** Opens the folder window (one at a time: lib/folderWindow). */
export const pickFolder = (title: string) => oneFolderWindow(() => sendJson<{ path: string }>("/api/pick/folder", { title }));
