import { ApiError, BASE, getJson, sendForm, sendJson, url } from "./http";
import type { Job, TemplateSummary } from "./platform";

// ------------------------------------------------------------------ design

export type ElementType =
	| "mcq"
	| "truefalse"
	| "integer"
	| "matrix"
	| "numeric"
	| "id"
	| "alpha"
	| "date"
	| "choice"
	| "barcode"
	| "qr"
	| "icr"
	| "handwriting"
	| "signature"
	| "photo"
	| "text"
	| "instructions"
	| "image"
	| "line"
	| "box";

export type ColumnSource = { type: "column"; column: string };
export type SerialSource = { type: "serial"; prefix: string; start: number; digits: number; step: number };
export type StaticSource = { type: "static"; value: string };
export type CodeSource = ColumnSource | SerialSource | StaticSource;

export type Prefill = { column: string; align?: "left" | "right" | "pad" } | null;

/** One element of a design. Type-specific properties live beside the common ones (all lengths mm). */
export type DesignElement = {
	id: string;
	type: ElementType;
	x: number;
	y: number;
	title?: string;
	[key: string]: unknown;
};

export type PageSettings = {
	size: string;
	width?: number;
	height?: number;
	orientation: "portrait" | "landscape";
	margin: number;
};

export type Theme = { ink: string; accent: string; bubbleLabels: "inside" | "none"; font: string };

export type Design = {
	version?: number;
	name?: string;
	description?: string;
	page: PageSettings;
	markers: { size: number; inset: number };
	theme: Theme;
	elements: DesignElement[];
	[key: string]: unknown;
};

export type DesignSchema = {
	version: number;
	pageSizes: Record<string, [number, number]>;
	page: PageSettings;
	markers: { size: number; inset: number };
	theme: Theme;
	elements: Record<ElementType, Record<string, unknown>>;
	common: Record<string, unknown>;
	sources: { column: ColumnSource; serial: SerialSource; static: StaticSource };
	enums: Record<string, string[]>;
	markerClearance: number;
};

export type DesignPreset = { id: string; name: string; description: string };

export type DesignStart = {
	design: Design;
	name: string;
	description: string;
	templateId: string | null;
	sourceId: string | null;
	builtin: boolean;
};

// ------------------------------------------------------------------ layout

export type Rect4 = [number, number, number, number];

export type RectShape = { t: "rect"; x: number; y: number; w: number; h: number; stroke: string | null; fill: string | null; lw: number; r: number; dash: number[] | null; corners: "all" | "top" };
export type LineShape = { t: "line"; x1: number; y1: number; x2: number; y2: number; color: string; lw: number; dash: number[] | null };
export type CircleShape = { t: "circle"; cx: number; cy: number; r: number; stroke: string | null; fill: string | null; lw: number };
export type WedgeShape = { t: "wedge"; cx: number; cy: number; r: number; start: number; extent: number; fill: string };
export type TextShape = { t: "text"; x: number; y: number; s: string; font: string; size: number; color: string; align: "left" | "center" | "right" };
export type BubbleShape = { t: "bubble"; cx: number; cy: number; d: number; label: string; ls?: number };
export type ImageShape = { t: "image"; x: number; y: number; w: number; h: number; asset: string; placeholder: string; font: string };
export type Shape = RectShape | LineShape | CircleShape | WedgeShape | TextShape | BubbleShape | ImageShape;

export type LayoutZone = { kind: string; name: string; rect: Rect4 };

export type LayoutElement = {
	id: string;
	type: ElementType;
	bounds: Rect4;
	columns: string[];
	bubbles: Array<{ cx: number; cy: number; d: number; label: string }>;
	zones: LayoutZone[];
	shapes: Shape[];
	prefill: string[];
};

export type Palette = { ink: string; accent: string; label: string; line: string; muted: string };

export type SheetLayout = {
	page: { width: number; height: number };
	frame: Rect4;
	markers: Array<{ cx: number; cy: number; size: number }>;
	palette: Palette;
	elements: LayoutElement[];
};

export type LintItem = { level: "error" | "warning"; element: string | null; message: string };

export type LayoutResponse = { ok: true; layout: SheetLayout; lint: LintItem[] } | { ok: false; error: string; lint: LintItem[]; layout?: undefined };

// ------------------------------------------------------------------ client

async function errorFrom(response: Response): Promise<ApiError> {
	let detail = `Request failed (${response.status})`;
	try {
		const body = await response.json();
		if (body && typeof body.detail === "string") detail = body.detail;
		else if (body && Array.isArray(body.detail) && body.detail[0]?.msg) detail = body.detail[0].msg;
	} catch {
		/* non-JSON error body */
	}
	return new ApiError(detail, response.status);
}

async function postBlob(path: string, body: unknown, signal?: AbortSignal): Promise<Blob> {
	const response = await fetch(`${BASE}${path}`, {
		method: "POST",
		headers: { "Content-Type": "application/json" },
		body: JSON.stringify(body),
		signal,
	});
	if (!response.ok) throw await errorFrom(response);
	return response.blob();
}

let schemaPromise: Promise<DesignSchema> | null = null;

/** Defaults and enums of the design document (cached for the session). */
export function getDesignSchema(): Promise<DesignSchema> {
	if (!schemaPromise) {
		schemaPromise = getJson<DesignSchema>("/api/design/schema").catch((error) => {
			schemaPromise = null;
			throw error;
		});
	}
	return schemaPromise;
}

export const listDesignPresets = () => getJson<{ presets: DesignPreset[] }>("/api/design/presets");

export const startDesign = (params: { templateId?: string | null; preset?: string | null }) =>
	getJson<DesignStart>("/api/design/start", { templateId: params.templateId ?? undefined, preset: params.preset ?? undefined });

export const layoutDesign = (design: Design) => sendJson<LayoutResponse>("/api/design/layout", { design });

export const previewDesignPng = (design: Design, width: number, signal?: AbortSignal) => postBlob("/api/design/preview", { design, width: Math.round(width) }, signal);

export const designPdf = (design: Design, name: string) => postBlob("/api/design/pdf", { design, name });

export const saveDesign = (body: { design: Design; name: string; description: string; templateId: string | null }) =>
	sendJson<{ ok: boolean; template: TemplateSummary }>("/api/design/save", body);

export function uploadDesignAsset(file: File) {
	const form = new FormData();
	form.append("file", file);
	return sendForm<{ asset: string; width: number; height: number }>("/api/design/asset", form);
}

export const designAssetUrl = (name: string) => url(`/api/design/asset/${encodeURIComponent(name)}`);

// ------------------------------------------------------------------ printing

export type SerialOverride = { prefix?: string; start?: number; digits?: number; step?: number };

export type PrintData = { dataId: string; filename: string; columns: string[]; count: number; sample: Array<Record<string, string>> };

export type PrintWarning = { level: "error" | "warning"; element: string | null; message: string; rows: number[]; count: number };

export type SerialSourceInfo =
	| { element: string; name: string; type: "barcode" | "qr"; prefix: string; start: number; digits: number; step: number; column?: undefined }
	| { element: string; name: string; type: "barcode" | "qr"; column: string; prefix?: undefined };

export type PrintPlan = { pages: number; warnings: PrintWarning[]; columnsUsed: string[]; rows: number; serialSources: SerialSourceInfo[] };

export type PrintRequest = { templateId: string; dataId?: string | null; copies: number; serial?: SerialOverride | null };

export type PrintResult = { path: string; pages: number; seconds: number; problems: Array<{ page: number; element: string; message: string }>; cancelled?: boolean };

export function uploadPrintData(file: File) {
	const form = new FormData();
	form.append("file", file);
	return sendForm<PrintData>("/api/print/data", form);
}

export const planPrint = (body: PrintRequest) => sendJson<PrintPlan>("/api/print/plan", body);

export const printDataRow = (dataId: string, index: number) => getJson<{ index: number; row: Record<string, string> }>("/api/print/row", { dataId, index });

export const printPreviewPng = (body: PrintRequest & { page: number; width: number }, signal?: AbortSignal) => postBlob("/api/print/preview", body, signal);

export const startPrint = (body: PrintRequest & { outputDir?: string | null; fileName?: string | null }) => sendJson<Job>("/api/print/start", body);

export const openPrinted = (path: string, folder = false) => sendJson<{ ok: boolean; path: string }>("/api/print/open", { path, folder });
