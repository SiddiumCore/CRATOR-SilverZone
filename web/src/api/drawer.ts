import { getJson, sendForm, sendJson, url } from "./http";
import type { BubbleField, TemplateDocument, TemplateSummary, Zone } from "./platform";

export type DraftPage = { index: number; width: number; height: number };
export type DraftInfo = { draftId: string; name: string; pages: DraftPage[]; warnings?: string[] };
export type AlignMode = "markers" | "page+markers" | "page" | "none";
export type AlignResult = {
	found: boolean;
	message?: string;
	pageDimensions: [number, number];
	processing: { width: number; height: number };
	markerRatio: number | null;
	preProcessors?: Array<{ name: string; options: Record<string, unknown> }>;
	centres?: Array<[number, number]>;
	/** Page-px rectangle shown by reference-full: the scan around the marker frame, for zones outside it. */
	referenceRect?: [number, number, number, number] | null;
	version: number;
};
export type Proposal = BubbleField & { confidence?: number; detected?: Array<[number, number]> };
export type SourceRef = { templateId?: string | null; draftId?: string | null };

export function uploadDocument(file: File) {
	const form = new FormData();
	form.append("file", file);
	return sendForm<DraftInfo>("/api/drawer/document", form);
}
export const draftPageUrl = (draftId: string, index: number, width = 900) => url(`/api/drawer/${draftId}/page/${index}`, { w: width });
export const draftReferenceUrl = (draftId: string, version: number) => url(`/api/drawer/${draftId}/reference`, { v: version });
export const draftReferenceFullUrl = (draftId: string, version: number) => url(`/api/drawer/${draftId}/reference-full`, { v: version });
/** A saved template's scan including the area around the marker frame (404 when it has none). */
export const templateReferenceFullUrl = (templateId: string, version?: string) => url(`/api/templates/${encodeURIComponent(templateId)}/reference-full`, { v: version });
export const alignDraft = (draftId: string, body: { page: number; mode: AlignMode; markerRect?: [number, number, number, number] | null }) =>
	sendJson<AlignResult>(`/api/drawer/${draftId}/align`, body);
export const proposeField = (body: SourceRef & { rect: [number, number, number, number]; kind?: string | null; startLabel?: number }) =>
	sendJson<Proposal>("/api/drawer/propose", body);
/** ``startLabel``: the first question number for detected question blocks (default 1). */
export const autodetectPage = (body: SourceRef & { startLabel?: number }) => sendJson<{ fields: Proposal[]; zones: Zone[]; stats?: Record<string, unknown> }>("/api/drawer/autodetect", body);
/** What the editor may offer: ``offlineHandwriting`` is true when this computer has the offline handwriting reader. */
export const getDrawerCapabilities = () => getJson<{ offlineHandwriting: boolean }>("/api/drawer/capabilities");
export const snapZone = (body: SourceRef & { rect: [number, number, number, number]; kind: string; symbology?: string }) =>
	sendJson<{ rect: [number, number, number, number]; value?: string | null; boxes?: number | null; found?: boolean; message?: string | null }>("/api/drawer/snap", body);
/** CRATOR's verdict on each printed value of a zone: may it be read once per print (ADR-061), and why not. */
export const checkReadOnce = (body: SourceRef & { values: Array<{ name: string; rect?: [number, number, number, number]; charset?: string }> }) =>
	sendJson<{ values: Array<{ name: string; ok: boolean; reason: string }> }>("/api/drawer/read-once", body);
export const saveDraftTemplate = (document: TemplateDocument, draftId: string) =>
	sendJson<{ ok: boolean; template: TemplateSummary }>("/api/drawer/save", { document, draftId });

/** How a new sheet's print lines up with the template's current picture (the frame check's own measure):
 * "good" as another scan of the same sheet, "low", "poor" (likely another sheet design), "none" (no picture yet). */
export type SheetMatch = { score: number | null; level: "good" | "low" | "poor" | "none" };
/** Another sheet under a saved template, lined up as a batch lines up its sheets. Shown with
 * ``draftReferenceFullUrl(sheetId, version)``; kept when the template is saved with ``sheet: sheetId``. */
export type SheetChange = { sheetId: string; version: number; referenceRect: [number, number, number, number]; match: SheetMatch; warnings: string[] };
export function changeTemplateSheet(templateId: string, file: File) {
	const form = new FormData();
	form.append("templateId", templateId);
	form.append("file", file);
	return sendForm<SheetChange>("/api/drawer/template-sheet", form);
}
