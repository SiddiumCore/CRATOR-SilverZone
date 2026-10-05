import type { HandwritingChoice } from "../api/agent";
import type { TemplateSummary } from "../api/platform";

/**
 * How the next run reads a template's handwriting boxes (the Process screen's
 * Offline | AI | Off choice; the same rules as src/generic/handwriting_plan.py).
 *
 * - Offline reads every box the offline reader can read: boxes set to offline,
 *   and boxes set to AI that hold one value. A box that holds several values
 *   (a contact band: parent's name, mobile, e-mail in one box) can only be read
 *   with AI; with Offline it is left blank.
 * - AI reads every box with AI. It is offered only when AI is set up.
 * - Off reads none (bubbles, barcodes and ICR boxes are always read).
 */
export type HandwritingOffer = {
	/** Handwriting boxes on the template (0: nothing to choose). */
	zones: number;
	/** Boxes the offline reader can read. */
	offline: number;
	/** Boxes only AI can read (several values in one box). */
	aiOnly: Array<{ name: string; values: string[] }>;
	/** What the next run does with the stored choice. */
	effective: HandwritingChoice;
	/** The choice is worth showing (false: no box can be read offline and AI is not set up). */
	choosable: boolean;
};

export function handwritingOffer(template: TemplateSummary | null, choice: HandwritingChoice, aiConfigured: boolean): HandwritingOffer {
	const zones = template?.zones?.handwriting ?? 0;
	// An older agent does not say which boxes need AI: count them all as readable offline.
	const readers = template?.handwritingReaders ?? { zones, offline: zones, aiOnly: [] };
	const offline = Math.min(zones, readers.offline);
	const aiOnly = readers.aiOnly ?? [];
	let effective: HandwritingChoice;
	if (choice === "off" || !zones) effective = "off";
	else if (choice === "ai" && aiConfigured) effective = "ai";
	else effective = offline > 0 ? "local" : "off";
	return { zones, offline, aiOnly, effective, choosable: zones > 0 && (offline > 0 || aiConfigured) };
}

export function plural(count: number, one: string, many = `${one}s`): string {
	return `${new Intl.NumberFormat().format(count)} ${count === 1 ? one : many}`;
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

/** The options of the handwriting choice, with their tooltips. AI is listed only when it is set up. */
export function handwritingOptions(aiConfigured: boolean, offlineUnavailable?: string) {
	return [
		{
			value: "local" as const,
			label: "Offline",
			tip: "Offline (on this computer)",
			tipDesc: "Free, and nothing leaves this computer. Reads every box that holds one value.",
			disabledReason: offlineUnavailable,
		},
		...(aiConfigured
			? [
					{
						value: "ai" as const,
						label: "AI",
						tip: "AI (most accurate)",
						tipDesc: "Best on messy writing, and reads boxes that hold several values. Each sheet's handwriting boxes are sent to AI: one request per sheet.",
					},
				]
			: []),
		{ value: "off" as const, label: "Off", tip: "Off", tipDesc: "Handwriting columns stay blank. Bubbles, barcodes and ICR boxes are still read." },
	];
}
