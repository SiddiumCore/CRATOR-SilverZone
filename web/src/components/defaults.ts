import { useCallback } from "react";
import { DEFAULT_PREFS, useApp, type WorkersMode } from "../lib/store";

/**
 * Defaults of the processing preferences (from DEFAULT_PREFS in lib/store.tsx).
 * `workersMode: "balanced"` means "the recommended count for this computer and
 * template" (capabilities.recommended_omr_threads from the agent); `workers` is
 * the Custom count, cleared by Use defaults.
 */
export const PROCESSING_DEFAULTS = {
	formats: [...DEFAULT_PREFS.formats],
	handwriting: DEFAULT_PREFS.handwriting,
	handwritingCard: DEFAULT_PREFS.handwritingCard,
	workersMode: DEFAULT_PREFS.workersMode,
	workers: DEFAULT_PREFS.workers,
	infoThreads: DEFAULT_PREFS.infoThreads,
	aiUnsureOnly: DEFAULT_PREFS.aiUnsureOnly,
	aiUnsureAuto: DEFAULT_PREFS.aiUnsureAuto,
	aiAfter: DEFAULT_PREFS.aiAfter,
	handwritingMode: DEFAULT_PREFS.handwritingMode,
	aiWhen: DEFAULT_PREFS.aiWhen,
};

/** The agent's default when it chooses the worker count itself. */
export const FALLBACK_WORKERS = 8;

/** The workers a run uses for a Processing performance choice (1 up to the maximum). */
export function workerCount(mode: WorkersMode, custom: number | null, recommended: number, maximum: number): number {
	if (mode === "maximum") return maximum;
	if (mode === "custom") return Math.max(1, Math.min(maximum, custom ?? recommended));
	return Math.max(1, Math.min(maximum, recommended));
}

/** Processing performance options (Process screen and Settings > Processing defaults). */
export const PERFORMANCE_OPTIONS: Array<{ value: WorkersMode; label: string; tip: string; tipDesc: string }> = [
	{ value: "balanced", label: "Balanced", tip: "Balanced", tipDesc: "The number of workers CRATOR recommends for this computer and template: fast, and the computer stays responsive." },
	{ value: "maximum", label: "Maximum", tip: "Maximum", tipDesc: "Every worker this computer can run. Fastest on a computer that does nothing else; other programs may feel slow during the run." },
	{ value: "custom", label: "Custom", tip: "Custom", tipDesc: "Choose the number of workers yourself." },
];

/**
 * The line under the Processing performance choice (Process screen and Settings).
 *
 * ``reading``: what keeps processors for handwriting in this run (Process screen):
 * offline reader processes, a little headroom for AI, or nothing. ``settings``: the
 * Settings defaults, worked out for a template without handwriting, say that a
 * template whose handwriting is read gets fewer.
 */
export function performanceHelp(mode: WorkersMode, workers: number, maximum: number, context: { reading?: "offline" | "ai" | null; settings?: boolean } = {}): string {
	const count = (value: number) => `${value} worker${value === 1 ? "" : "s"}`;
	const reading = context.reading === "offline" ? "reading handwriting offline" : context.reading === "ai" ? "reading handwriting with AI" : "";
	if (context.settings) {
		const fewer = "fewer while a template's handwriting is read, which needs some processors";
		if (mode === "custom") return `Up to ${count(maximum)} on this computer; ${fewer}.`;
		if (mode === "maximum") return `Uses ${count(workers)}, the most this computer supports, for a template without handwriting; ${fewer}.`;
		return `Uses ${count(workers)} for a template without handwriting; ${fewer}.`;
	}
	if (mode === "custom") return reading ? `Up to ${count(maximum)} on this computer while it is also ${reading}.` : `Up to ${count(maximum)} on this computer.`;
	if (mode === "maximum") return reading ? `Uses ${count(workers)}, the most while also ${reading}.` : `Uses ${count(workers)}, the most this computer supports.`;
	return reading ? `Uses ${count(workers)} (some processors are kept for ${reading}).` : `Uses ${count(workers)}.`;
}

/** Deep equality for plain JSON values (object key order does not matter). */
export function sameValue(a: unknown, b: unknown): boolean {
	return stableJson(a) === stableJson(b);
}

function stableJson(value: unknown): string {
	return JSON.stringify(value, (_key, item) =>
		item && typeof item === "object" && !Array.isArray(item)
			? Object.keys(item)
					.sort()
					.reduce<Record<string, unknown>>((sorted, key) => ((sorted[key] = (item as Record<string, unknown>)[key]), sorted), {})
			: item,
	);
}

/**
 * Runs `restore`, then shows "Defaults restored" with an Undo action that runs
 * `undo` (which should put back exactly the values `restore` replaced).
 */
export function useRestoreDefaults() {
	const { toast } = useApp();
	return useCallback(
		(restore: () => void, undo: () => void) => {
			restore();
			toast("success", "Defaults restored", undefined, { label: "Undo", onClick: undo });
		},
		[toast],
	);
}
