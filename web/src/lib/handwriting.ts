import type { HandwritingChoice } from "../api/agent";
import type { TemplateSummary } from "../api/platform";
import type { AiWhen, HandwritingMode } from "./handwritingMode";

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

// ------------------------------------------------------------------ the one choice (ADR-067)

/** What the agent of this screen understands (GET /system/paths features); `known` false while not answered yet. */
export type AgentFeatures = { known: boolean; handwritingEngine: boolean; handwritingTemplate: boolean; aiBatch: boolean };

export type RunPlan = {
	/** The choice the run follows: the stored one, or Without AI when With AI check cannot be (no AI key). */
	effective: HandwritingMode;
	/** The stored With AI check cannot be used on this computer: no AI key. */
	aiUnavailable: boolean;
	/** With AI check reads with AI while the sheets are read (Settings: While reading; or no box can be read here). */
	aiWhileReading: boolean;
	/** The worker engine sent ("template": each box as set, AI reading its boxes during the run). */
	engine: HandwritingChoice;
	/** The run request's handwriting fields (POST /session/{id}/run). */
	request: { handwritingEngine?: HandwritingChoice; extractContactInfo: boolean; aiUnsureAfter: boolean; aiAfter?: "batch" | "off" };
	/** GET /system/paths: what the run reads with AI during the reading and on this computer, for the worker split.
	 * From the same engine as the request, so the two never disagree (owner's mode on 6-12 processors, ADR-067). */
	budget: { gemini: boolean; offline: boolean };
	offer: HandwritingOffer;
	/** ADR-070: a template with no handwriting box whose correction window is checked with AI ("corrections only"): the
	 * choice is AI's check of the windows; nothing else is read. */
	checksOnly: boolean;
};

/** ADR-070: the template has no handwriting or boxed-character box and a correction window checked with AI: its only AI
 * work is the windows (src/generic/handwriting_plan.py corrections_only). */
export function correctionsOnly(template: TemplateSummary | null): boolean {
	return Boolean(template?.correctionAi) && !(template?.zones?.handwriting ?? 0) && !(template?.zones?.icr ?? 0);
}

/**
 * The run a handwriting choice makes, for the request and for the worker count alike (ADR-067). Every earlier
 * combination keeps its request byte for byte (see `modeFromLegacy`): With AI check is the Google batch after a reading
 * on this computer (engine "local", aiAfter "batch"), or AI during the reading (engine "template") when Settings say
 * While reading or when no box can be read on this computer (a batch needs a reading here first); Without AI is engine
 * "local" (Don't read on a template whose every box needs AI: nothing can be read here); Don't read is "off". The
 * requests that differ from the earlier screens' are listed in ADR-067 (tests/ProcessPlain.test.ts proves the list).
 */
export function runPlan(template: TemplateSummary | null, mode: HandwritingMode, aiWhen: AiWhen, aiConfigured: boolean, features: AgentFeatures): RunPlan {
	const offer = handwritingOffer(template, "template", aiConfigured);
	const aiUnavailable = mode === "ai" && !aiConfigured;
	if (correctionsOnly(template)) {
		// ADR-070: no box to read; With AI check sends the windows the check on this computer flags to AI, after the reading
		// (the Google batch, its second round for the values) or right after it (Settings: During the reading), as on a
		// template with boxes. Without AI and Don't read leave the Correction to the check on this computer.
		const effective: HandwritingMode = aiUnavailable ? "computer" : mode;
		const sendsBatch = effective === "ai" && aiWhen === "batch" && features.aiBatch;
		const engine: HandwritingChoice = effective === "ai" ? "template" : "off";
		return {
			effective,
			aiUnavailable,
			aiWhileReading: effective === "ai" && !sendsBatch,
			engine,
			request: { handwritingEngine: engine, extractContactInfo: engine !== "off", aiUnsureAfter: false, ...(features.aiBatch ? { aiAfter: sendsBatch ? "batch" as const : "off" as const } : {}) },
			budget: { gemini: false, offline: false },  // no reader beside the bubble workers: the plain split
			offer,
			checksOnly: true,
		};
	}
	let effective: HandwritingMode = !offer.zones ? "off" : aiUnavailable ? "computer" : mode;
	// Without AI on a template whose every box needs AI (several values, no box for each) reads nothing: Don't read,
	// as Offline only was there before (it was greyed and read as Off).
	if (effective === "computer" && offer.offline === 0) effective = "off";
	const batchPossible = aiWhen === "batch" && features.aiBatch && offer.offline > 0;
	let engine: HandwritingChoice;
	if (effective === "off") engine = "off";
	else if (effective === "computer") engine = "local";
	else engine = batchPossible ? "local" : "template";
	const reading = handwritingOffer(template, engine, aiConfigured);
	let fields: { handwritingEngine?: HandwritingChoice; extractContactInfo: boolean };
	if (features.handwritingTemplate || !features.known) fields = { handwritingEngine: engine, extractContactInfo: engine !== "off" };
	else if (features.handwritingEngine) {
		fields = engine === "template" && reading.readsAi ? { extractContactInfo: true } : { handwritingEngine: engine === "off" ? "off" : "local", extractContactInfo: engine !== "off" };
	} else fields = { extractContactInfo: engine === "template" ? reading.readsAi || offer.aiBoxes === 0 : engine === "local" && offer.aiBoxes === 0 };
	const sendsBatch = effective === "ai" && batchPossible;
	return {
		effective,
		aiUnavailable,
		aiWhileReading: effective === "ai" && !batchPossible,
		engine,
		request: { ...fields, aiUnsureAfter: false, ...(features.aiBatch ? { aiAfter: sendsBatch ? "batch" as const : "off" as const } : {}) },
		budget: { gemini: reading.readsAi, offline: reading.readsOffline },
		offer,
		checksOnly: false,
	};
}

export type ChoiceRow = { value: HandwritingMode; label: string; line: string; disabled: boolean; tag?: string };

/**
 * The three rows of the choice and the lines under them (one short line each; ADR-067, the owner's approval of
 * 23 November 2026), and the notes that apply to this template only (`notes`). `template` null: Settings, any template.
 */
export function handwritingRows(plan: RunPlan | null, aiConfigured: boolean, aiWhen: AiWhen, template: TemplateSummary | null): { rows: ChoiceRow[]; notes: string[] } {
	const offer = plan?.offer ?? null;
	if (plan?.checksOnly) {
		// ADR-070: the three choices of a template with no handwriting box: AI checks the correction windows, or not.
		const whileReading = plan.effective === "ai" ? plan.aiWhileReading : aiWhen === "now";
		const aiLine = !aiConfigured ? "Needs an AI key on this computer."
			: whileReading ? "Google AI checks the corrections right after the reading. Paid." : "Google AI checks the corrections. Paid; files a few minutes later.";
		return {
			rows: [
				{ value: "ai", label: "With AI check", line: aiLine, disabled: !aiConfigured, tag: aiConfigured ? "Recommended" : undefined },
				{ value: "computer", label: "Without AI", line: "Free. The corrections are checked on this computer.", disabled: false },
				{ value: "off", label: "Don\u2019t read", line: "As Without AI: this template has no handwriting box.", disabled: false },
			],
			notes: [],
		};
	}
	// What With AI check does (or would do, when another row is chosen): AI while reading, or the batch after it.
	const whileReading = plan?.effective === "ai" ? plan.aiWhileReading : aiWhen === "now" || Boolean(offer && offer.zones > 0 && offer.offline === 0);
	const noAiBox = Boolean(offer && offer.zones > 0 && offer.aiBoxes === 0);
	let aiLine = whileReading ? "Google AI reads every sheet during the reading. Paid." : "Google AI checks every sheet. Paid; files a few minutes later.";
	if (noAiBox) aiLine = whileReading ? "No box on this template is set to AI: nothing is sent during the reading." : "Google AI checks the unclear values. Paid; files a few minutes later.";
	if (!aiConfigured) aiLine = "Needs an AI key on this computer.";
	const nothingHere = Boolean(offer && offer.zones > 0 && offer.offline === 0);
	const rows: ChoiceRow[] = [
		{ value: "ai", label: "With AI check", line: aiLine, disabled: !aiConfigured, tag: aiConfigured ? "Recommended" : undefined },
		{ value: "computer", label: "Without AI", line: nothingHere ? "Every box here needs AI: nothing is read on this computer." : "Free. Nothing is sent from this computer.", disabled: nothingHere },
		{ value: "off", label: "Don\u2019t read", line: "Handwriting columns stay empty.", disabled: false },
	];
	const notes: string[] = [];
	if (plan && offer) {
		const blank = offer.aiOnly.map((zone) => zone.name);
		if (plan.effective === "computer" && blank.length && !nothingHere) notes.push(`${boxNames(blank)} ${blank.length === 1 ? "stays" : "stay"} empty: only AI can read ${blank.length === 1 ? "it" : "them"}.`);
		// ADR-068: AI during the reading checks the correction windows too, at once after the reading (with a box read with
		// AI: the agent's at-once pass follows such a reading).
		if (template?.correctionAi && (plan.effective !== "ai" || (plan.aiWhileReading && noAiBox))) notes.push("Corrections are checked without AI.");
	}
	return { rows, notes };
}
