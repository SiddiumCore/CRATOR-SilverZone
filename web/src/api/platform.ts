import { deleteJson, getJson, sendForm, sendJson, url } from "./http";

// ---------------------------------------------------------------- templates

export type FieldKind = "mcq" | "truefalse" | "integer" | "matrix" | "numeric" | "id" | "alpha" | "date" | "choice" | "grid";
export type ZoneKind = "barcode" | "qr" | "icr" | "handwriting" | "image";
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
	join?: { column?: string; trim?: boolean; blank?: string; multi?: string; literals?: Record<string, string> } | null;
	pattern?: string | null;
	emptyValue?: string;
	confidence?: number;
	detected?: Array<[number, number]>;
};

export type Zone = {
	id: string;
	kind: ZoneKind;
	name: string;
	rect: [number, number, number, number];
	required?: boolean;
	symbology?: string;
	boxes?: number;
	charset?: string;
	engine?: "gemini" | "local";
	outputs?: Array<{ name: string; hint?: string; rect?: [number, number, number, number]; charset?: string }>;
	value?: string;
};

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
	review?: { lowConfidenceMargin?: number };
	reference?: string;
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
	columns: number;
	hasThumbnail: boolean;
	hasReference: boolean;
	usesMarkers: boolean;
	hasDesign: boolean;
	problem: string | null;
};

export const listTemplates = () => getJson<{ templates: TemplateSummary[] }>("/api/templates");
export const getTemplate = (id: string) => getJson<{ document: TemplateDocument; summary: TemplateSummary }>(`/api/templates/${encodeURIComponent(id)}`);
export const thumbnailUrl = (id: string, version?: string) => url(`/api/templates/${encodeURIComponent(id)}/thumbnail`, { v: version });
export const referenceUrl = (id: string, version?: string) => url(`/api/templates/${encodeURIComponent(id)}/reference`, { v: version });
export const templateAssetUrl = (id: string, name: string) => url(`/api/templates/${encodeURIComponent(id)}/asset/${encodeURIComponent(name)}`);
export const exportTemplateUrl = (id: string) => url(`/api/templates/${encodeURIComponent(id)}/export`);

export const saveTemplate = (document: TemplateDocument, id?: string | null) =>
	sendJson<{ ok: boolean; template: TemplateSummary }>("/api/templates", { document, id: id || null });
export const validateTemplate = (document: TemplateDocument) =>
	sendJson<{ ok: boolean; error?: string; columns?: string[]; questions?: number; identity?: string[]; pageDimensions?: [number, number] }>("/api/templates/validate", { document });
export const duplicateTemplate = (id: string, name?: string) =>
	sendJson<{ ok: boolean; template: TemplateSummary }>(`/api/templates/${encodeURIComponent(id)}/duplicate`, { name: name || null });
export const deleteTemplate = (id: string) => deleteJson<{ ok: boolean }>(`/api/templates/${encodeURIComponent(id)}`);
export function importTemplate(file: File) {
	const form = new FormData();
	form.append("file", file);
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
export type OverlayZone = { id: string; kind: ZoneKind; name: string; rect: [number, number, number, number]; columns: string[] };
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
};
export type TestResult = { pageDimensions: [number, number]; columns: string[]; overlay: Overlay; sheets: TestSheet[]; lowConfidenceMargin?: number };

export const sampleFiles = (inputDir: string, count = 5, spread = true) =>
	sendJson<{ total: number; paths: string[] }>("/api/files/sample", { inputDir, count, spread });
export type Calibration = { dx: number; dy: number; lowConfidenceMargin?: number };
export const testTemplate = (body: { templateId?: string; draftId?: string; document?: TemplateDocument; paths?: string[]; inputDir?: string; count?: number; markerData?: string; calibration?: Calibration | null }) =>
	sendJson<TestResult>("/api/templates/test", body);
export const autoCalibrate = (body: { templateId: string; paths: string[]; calibration?: Calibration | null }) =>
	sendJson<{ dx: number; dy: number; gain: number; aligned: boolean; atLimit: boolean; sheets: number }>("/api/templates/calibrate/auto", body);
export const saveCalibration = (templateId: string, calibration: Calibration) =>
	sendJson<{ ok: boolean; template: TemplateSummary; copied: boolean }>(`/api/templates/${encodeURIComponent(templateId)}/calibrate`, calibration);

// ------------------------------------------------------------------ results

export type RunEntry = {
	dir: string;
	name: string;
	template: string;
	templateId: string;
	created: string;
	counts: { total: number; ok: number; review: number; error: number };
	rate: number | null;
	inputDir: string;
	evaluated: boolean;
};

export type RunSummary = {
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
		workers?: { processes: number; threadsPerProcess: number };
		seconds: number;
		sheetsPerMinute: number | null;
	};
	statusCounts: { ok: number; review: number; error: number };
	issueCounts: Record<string, number>;
	reviewedCount: number;
	pageDimensions: [number, number];
	overlay: Overlay;
	questions: Array<{ column: string; field: string; kind: string; options: string[]; multi: boolean }>;
	identityColumns: string[];
	setColumns: string[];
	infoColumns: string[];
	handwritingZones: Zone[];
	files: Record<string, string>;
	evaluation: { updated: number } | null;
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
};

export type SheetDetail = SheetRow & {
	path: string;
	marked: Record<string, string>;
	stats: Record<string, [number, number, number]>;
	zones: Record<string, { v?: string; fmt?: string; ok?: boolean; low?: boolean }>;
	light: string[];
	aligned: boolean;
	hwError?: string | null;
};

export const listRuns = () => getJson<{ runs: RunEntry[] }>("/api/runs");
export const openRun = (body: { dir?: string; pick?: boolean }) => sendJson<{ ok: boolean; dir: string; summary: RunSummary["summary"] }>("/api/runs/open", body);
export const forgetRun = (dir: string) => sendJson<{ ok: boolean }>("/api/runs/forget", { dir });
export const peekRun = (dir: string) => getJson<{ exists: boolean; sheets?: number; corrected?: number; verified?: number; graded?: boolean }>("/api/runs/peek", { dir });
export const runSummary = (dir: string) => getJson<RunSummary>("/api/runs/summary", { dir });
export const runSheets = (dir: string, params: { status?: string; issue?: string; q?: string; offset?: number; limit?: number; columns?: string } = {}) =>
	getJson<{ total: number; offset: number; columns: string[]; sheets: SheetRow[] }>("/api/runs/sheets", { dir, ...params });
export const runSheet = (dir: string, i: number) => getJson<SheetDetail>("/api/runs/sheet", { dir, i });
export const sheetImageUrl = (dir: string, i: number, width = 1240, aligned = true, version = 0) =>
	url("/api/runs/sheet/image", { dir, i, w: width, aligned: aligned ? 1 : 0, v: version });
export const editSheet = (dir: string, i: number, values: Record<string, string>, verified?: boolean) =>
	sendJson<{ ok: boolean; sheet: SheetRow }>("/api/runs/sheet/edit", { dir, i, values, verified });
export const exportRun = (dir: string, formats: string[]) => sendJson<{ ok: boolean; files: Record<string, unknown> }>("/api/runs/export", { dir, formats });
export const openRunPath = (dir: string, which: "folder" | "csv" | "xlsx" | "accdb" | "pdf" | "sheet", extra: { i?: number; file?: string } = {}) =>
	sendJson<{ ok: boolean; path: string }>("/api/runs/open-path", { dir, which, ...extra });
export const startRunHandwriting = (dir: string, infoThreads = 8, formats: string[] = ["csv", "xlsx"]) =>
	sendJson<Job>("/api/runs/handwriting", { dir, infoThreads, formats });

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
export const cancelJob = (id: string) => sendJson<Job>(`/api/jobs/${id}/cancel`, {});

export async function waitForJob(id: string, onUpdate?: (job: Job) => void, intervalMs = 600): Promise<Job> {
	for (;;) {
		const job = await getJob(id);
		onUpdate?.(job);
		if (job.state !== "running" && job.state !== "queued") return job;
		await new Promise((resolve) => window.setTimeout(resolve, intervalMs));
	}
}

export const pickFolder = (title: string) => sendJson<{ path: string }>("/api/pick/folder", { title });
