/**
 * The Process screen's one handwriting choice (ADR-067, owner's approval of 23 November 2026), and how it maps to the
 * preferences of the screens before it (As set in the template / Offline only / Off, the switch "Read offline first,
 * then send to AI" and "When the batch is done"), which are still written so that an older build reading them does
 * the same as this one.
 *
 * - "ai"       With AI check: read on this computer, then Google AI checks every sheet (Settings > AI "When AI checks
 *              the handwriting": after the reading in one batch at half price, the default; or while reading, full price).
 * - "computer" Without AI: read on this computer only; nothing is sent.
 * - "off"      Don't read: handwriting columns stay empty.
 */
import type { HandwritingChoice } from "../api/agent";

export type HandwritingMode = "ai" | "computer" | "off";
export type AiWhen = "batch" | "now";

/** The fields of the earlier screens (lib/store.tsx Preferences). */
export type LegacyHandwriting = {
	handwriting: HandwritingChoice;
	aiUnsureOnly: boolean;
	aiUnsureAuto: boolean;
	aiAfter: "batch" | "now";
};

export const HANDWRITING_MODES: HandwritingMode[] = ["ai", "computer", "off"];

/** What the earlier screens store for a choice of this one: the same run from an older build. */
export function legacyHandwriting(mode: HandwritingMode, aiWhen: AiWhen): LegacyHandwriting {
	if (mode === "off") return { handwriting: "off", aiUnsureOnly: false, aiUnsureAuto: true, aiAfter: "batch" };
	if (mode === "computer") return { handwriting: "local", aiUnsureOnly: false, aiUnsureAuto: true, aiAfter: "batch" };
	if (aiWhen === "now") return { handwriting: "template", aiUnsureOnly: false, aiUnsureAuto: true, aiAfter: "batch" };
	return { handwriting: "template", aiUnsureOnly: true, aiUnsureAuto: true, aiAfter: "batch" };
}

/**
 * The choice an earlier screen's saved preferences become (once). Every saved combination keeps its run, except
 * "Unsure sheets now", which is no longer offered on Process: it becomes With AI check in the half-price batch, and
 * the screen says so once (`notice`; owner, 23 November 2026). "Later, from Results" was a reading on this computer.
 */
export function modeFromLegacy(old: Partial<LegacyHandwriting>): { mode: HandwritingMode; aiWhen: AiWhen; notice: boolean } {
	const handwriting = old.handwriting ?? "template";
	const switchOn = old.aiUnsureOnly ?? true;
	const auto = old.aiUnsureAuto ?? true;
	const after = old.aiAfter ?? "batch";
	if (handwriting === "off") return { mode: "off", aiWhen: "batch", notice: false };
	if (switchOn) {
		if (!auto) return { mode: "computer", aiWhen: "batch", notice: false };
		return { mode: "ai", aiWhen: "batch", notice: after === "now" };
	}
	if (handwriting === "local") return { mode: "computer", aiWhen: "batch", notice: false };
	return { mode: "ai", aiWhen: "now", notice: false };
}
