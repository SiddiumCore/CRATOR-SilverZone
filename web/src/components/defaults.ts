import { useCallback } from "react";
import { DEFAULT_PREFS, useApp } from "../lib/store";

/**
 * Defaults of the processing preferences (from DEFAULT_PREFS in lib/store.tsx).
 * `workers: null` means "the recommended count for this computer"
 * (capabilities.recommended_omr_threads from the agent).
 */
export const PROCESSING_DEFAULTS = {
	formats: [...DEFAULT_PREFS.formats],
	readHandwriting: DEFAULT_PREFS.readHandwriting,
	workers: DEFAULT_PREFS.workers,
	infoThreads: DEFAULT_PREFS.infoThreads,
};

/** The agent's default when it chooses the worker count itself. */
export const FALLBACK_WORKERS = 8;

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
