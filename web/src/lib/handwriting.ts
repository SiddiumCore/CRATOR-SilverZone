import type { HandwritingChoice } from "../api/agent";
import type { TemplateSummary } from "../api/platform";

/**
 * How the next run reads a template's handwriting boxes (the Process screen's
 * As set in the template | Offline only | Off choice; the same rules as
 * src/generic/handwriting_plan.py). Each box is read the way it is set in the
 * template; Offline only stops a run from using AI.
 *
 * - As set in the template: boxes set to Offline are read offline, boxes set to
 *   AI with AI. Until AI is set up, boxes set to AI that the offline reader can
 *   read are read offline, and the others stay blank.
 * - Offline only: no AI. Boxes set to AI that hold one value, or several values
 *   each with its own box, are read offline; a box that holds several values
 *   without a box for each (a contact band: parent's name, mobile, e-mail in one
 *   box) can only be read with AI, so it stays blank.
 * - Off reads none (bubbles, barcodes and ICR boxes are always read).
 *
 * On a template with no box set to AI, the first two mean the same thing: only
 * one reading option is shown.
 */
export type HandwritingOffer = {
	/** Handwriting boxes on the template (0: nothing to choose). */
	zones: number;
	/** Boxes the offline reader can read (set to Offline, or set to AI with one value or a box for each value). */
	offline: number;
	/** Boxes set to AI in the template. */
	aiBoxes: number;
	/** Boxes set to Offline in the template. */
	offlineBoxes: number;
	/** Boxes only AI can read (set to AI, several values in one box without a box for each). */
	aiOnly: Array<{ name: string; values: string[] }>;
	/** What the next run does with the stored choice. */
	effective: HandwritingChoice;
	/** No box is set to AI: Offline only would read exactly what As set in the template reads, so it is not offered. */
	same: boolean;
	/** The next run reads at least one box with AI. */
	readsAi: boolean;
	/** The next run reads at least one box offline. */
	readsOffline: boolean;
	/** The choice is worth showing (false: no box can be read offline and AI is not set up). */
	choosable: boolean;
};

export function handwritingOffer(template: TemplateSummary | null, choice: HandwritingChoice, aiConfigured: boolean): HandwritingOffer {
	const zones = template?.zones?.handwriting ?? 0;
	// An older agent does not say which boxes need AI: count them all as readable offline.
	const readers = template?.handwritingReaders ?? { zones, offline: zones, aiOnly: [] };
	const offline = Math.min(zones, readers.offline);
	const aiOnly = readers.aiOnly ?? [];
	const aiBoxes = Math.min(zones, template?.handwritingEngines?.gemini ?? aiOnly.length);
	const offlineBoxes = zones - aiBoxes;
	const same = aiBoxes === 0;
	let effective: HandwritingChoice;
	if (choice === "off" || !zones) effective = "off";
	else if (choice === "local" && !same) effective = offline > 0 ? "local" : "off";
	else effective = "template";
	const readsAi = effective === "template" && aiBoxes > 0 && aiConfigured;
	// Read offline: the boxes set to Offline, and the boxes set to AI the offline reader can read unless AI reads them.
	const readsOffline = effective !== "off" && (offlineBoxes > 0 || (!readsAi && aiBoxes - aiOnly.length > 0));
	return { zones, offline, aiBoxes, offlineBoxes, aiOnly, effective, same, readsAi, readsOffline, choosable: zones > 0 && (offline > 0 || aiConfigured) };
}

export function plural(count: number, one: string, many = `${one}s`): string {
	return `${new Intl.NumberFormat().format(count)} ${count === 1 ? one : many}`;
}

/** A batch's sheets in a list: "1,234 sheets", or "- sheets" while its count is not known (a batch not shown since the
 * agent started whose record was held: the agent sends null, the Results list shows "-"), never a false "0 sheets". */
export function sheetCount(total: number | null | undefined): string {
	return typeof total === "number" && Number.isFinite(total) ? plural(total, "sheet") : "- sheets";
}

/** “Contact details” / “A” and “B” / 4 boxes (“A”, “B”, “C”, “D”): the boxes only AI can read, by name. */
export function boxNames(names: string[]): string {
	const quoted = names.map((name) => `“${name}”`);
	if (quoted.length <= 1) return quoted[0] ?? "";
	if (quoted.length === 2) return `${quoted[0]} and ${quoted[1]}`;
	return `${quoted.length} boxes (${quoted.join(", ")})`;
}

/** “Contact details” holds / “A” and “B” hold: the subject of a sentence about those boxes. */
export function boxesHold(names: string[]): string {
	return `${boxNames(names)} ${names.length === 1 ? "holds" : "hold"}`;
}

export const HANDWRITING_LABELS: Record<HandwritingChoice, string> = { template: "As set in the template", local: "Offline only", off: "Off" };

/**
 * The options of the handwriting choice, with tooltips that say what each does with the
 * boxes set to Offline and the boxes set to AI. `offer`: the Process screen's template
 * (null: Settings, any template). On a template with no box set to AI, Offline only is not
 * listed (it would read exactly the same).
 */
export function handwritingOptions(offer: Pick<HandwritingOffer, "same"> | null, aiConfigured: boolean, offlineUnavailable?: string) {
	const allOffline = Boolean(offer?.same);
	const aiPart = aiConfigured ? "boxes set to AI are read with AI (one request per sheet, using your AI key)" : "boxes set to AI are read with AI once AI is set up; until then, those the offline reader can read (one value, or a box for each value) are read offline and the others stay blank";
	return [
		{
			value: "template" as const,
			label: HANDWRITING_LABELS.template,
			tip: HANDWRITING_LABELS.template,
			tipDesc: allOffline
				? "Every handwriting box on this template is set to Offline: each is read on this computer. Free, and nothing leaves this computer."
				: `Each box is read the way it is set in the template: boxes set to Offline are read on this computer, and ${aiPart}.`,
		},
		...(allOffline
			? []
			: [
					{
						value: "local" as const,
						label: HANDWRITING_LABELS.local,
						tip: HANDWRITING_LABELS.local,
						tipDesc: "No AI this run. Boxes set to Offline are read on this computer, and so are boxes set to AI that hold one value or have a box for each value. A box set to AI that holds several values without a box for each stays blank.",
						disabledReason: offlineUnavailable,
					},
				]),
		{ value: "off" as const, label: HANDWRITING_LABELS.off, tip: HANDWRITING_LABELS.off, tipDesc: "No box is read: handwriting columns stay blank. Bubbles, barcodes and ICR boxes are still read." },
	];
}
