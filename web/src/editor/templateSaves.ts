import { ApiError } from "../api/http";
import type { TemplateDocument, TemplateSummary } from "../api/platform";
import { mergeTemplates } from "../lib/templateMerge";

/**
 * Saving a template from the drawer without writing over a save made elsewhere (owner, 14 November 2026: an Edit
 * template tab opened before the Results screen saved a column order wrote its old copy over it).
 *
 * Every save says the revision the tab read. A template saved elsewhere since answers 409 ``template_changed``; the
 * tab then reads it again and combines the two (lib/templateMerge.ts): when they changed different parts, the
 * combined template is saved (against the revision just read; again if it changed once more meanwhile); when both
 * changed the same part, or something that cannot be classified, nothing is written and the person decides.
 */

export type Loaded = { document: TemplateDocument; summary: TemplateSummary };
export type TemplateApi = {
	save: (document: TemplateDocument, id: string, sheet: string | null, baseRevision: string | null) => Promise<{ template: TemplateSummary }>;
	load: (id: string) => Promise<Loaded>;
};

export type SaveOutcome =
	/** Written. ``kept``: what had been changed elsewhere and was kept (empty for a plain save). */
	| { kind: "saved"; document: TemplateDocument; summary: TemplateSummary; kept: string[] }
	/** Not written: both sides changed the same part (``conflicts``); ``fresh`` is the template as saved now. */
	| { kind: "conflict"; conflicts: string[]; theirs: string[]; mine: string[]; fresh: Loaded };

export function isTemplateChanged(error: unknown): boolean {
	return error instanceof ApiError && error.status === 409 && error.code === "template_changed";
}

/** Save ``mine`` (the tab's document, read as ``base`` at ``baseRevision``, its sheet's pictures at ``basePicture``;
 * ``sheet``: a new sheet saved with it). Other errors are thrown. */
export async function saveWithoutOverwriting(
	api: TemplateApi,
	id: string,
	base: TemplateDocument,
	mine: TemplateDocument,
	baseRevision: string | null,
	sheet: string | null = null,
	basePicture?: string | null,
): Promise<SaveOutcome> {
	let document = mine;
	let revision = baseRevision;
	let kept: string[] = [];
	for (let attempt = 0; attempt < 3; attempt++) {
		try {
			const response = await api.save(document, id, sheet, revision);
			return { kind: "saved", document, summary: response.template, kept };
		} catch (error) {
			if (!isTemplateChanged(error)) throw error;
		}
		const fresh = await api.load(id);
		// A new picture is a change to the sheet even when the document stays as it was (templateMerge.ts); one saved
		// elsewhere is seen when the tab knows the pictures it read.
		const pictures = {
			base: basePicture === undefined ? "not known" : basePicture,
			mine: sheet ? `new sheet ${sheet}` : undefined,
			theirs: basePicture === undefined ? undefined : fresh.summary.pictureRevision,
		};
		const outcome = mergeTemplates(base, mine, fresh.document, pictures);
		if (!outcome.ok) return { kind: "conflict", conflicts: outcome.conflicts, theirs: outcome.theirs, mine: outcome.mine, fresh };
		document = outcome.document;
		revision = fresh.summary.revision ?? null;
		kept = outcome.theirs;
	}
	throw new Error("The template keeps being saved somewhere else. Close the other tab, then save again.");
}

/** A tab with no unsaved changes: the template as saved now when it changed since ``revision`` was read, else null. */
export async function changedSince(api: TemplateApi, id: string, revision: string | null): Promise<Loaded | null> {
	const fresh = await api.load(id);
	return fresh.summary.revision && revision && fresh.summary.revision !== revision ? fresh : null;
}
