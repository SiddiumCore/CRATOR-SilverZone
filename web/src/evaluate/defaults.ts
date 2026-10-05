import { useCallback } from "react";
import type { EvalConfig, EvalContext, Marks } from "../api/evaluate";
import { sameValue, useRestoreDefaults } from "../components/defaults";

export { sameValue };

/**
 * Files grading writes unless changed: the Excel results and the analysis PDF.
 * Checked sheets are off: they write one image for every sheet.
 */
export const DEFAULT_OUTPUTS = { xlsx: true, csv: false, report: true, studentReports: false, checkedSheets: false };

/** DEFAULT_MARKS in src/scoring/config.py: +1 correct, 0 wrong, 0 blank, several marks = wrong. */
export const DEFAULT_MARKS: Marks = { correct: 1, wrong: 0, blank: 0, multi: "wrong" };

export type EvalDefaults = Pick<EvalConfig, "marks" | "sections" | "overrides" | "totals" | "grading" | "pass" | "ranking" | "percentile" | "errorSheets" | "setColumn" | "defaultSet"> & {
	/** Template-specific; null when this agent does not send its defaults and the config was already saved. */
	studentColumns: string[] | null;
};

/**
 * The defaults of every evaluation setting, as default_config() in
 * src/scoring/config.py builds them for this run's template. The agent sends
 * them as `context.defaults`; without it, the template-independent values are
 * the same constants, the set field is the template's first set field, and the
 * student columns are known only while the config is still the default one.
 */
export function evalDefaults(context: EvalContext): EvalDefaults {
	const server = (context as EvalContext & { defaults?: EvalConfig | null }).defaults;
	if (server) {
		return {
			marks: server.marks,
			sections: server.sections,
			overrides: server.overrides,
			totals: server.totals,
			grading: server.grading,
			pass: server.pass,
			ranking: server.ranking,
			percentile: server.percentile,
			errorSheets: server.errorSheets,
			setColumn: server.setColumn,
			defaultSet: server.defaultSet,
			studentColumns: server.studentColumns,
		};
	}
	return {
		marks: DEFAULT_MARKS,
		sections: [],
		overrides: {},
		totals: { floor: null, cap: null, grace: { mode: "none", marks: 0 } },
		grading: { bands: [] },
		pass: { percent: null, sectionMin: {} },
		ranking: { method: "standard", tieBreak: [], groupBy: null },
		percentile: "nta",
		errorSheets: "exclude",
		setColumn: context.setFields[0]?.column ?? null,
		defaultSet: null,
		studentColumns: context.saved ? null : context.config.studentColumns,
	};
}

type Update = (fn: (config: EvalConfig) => EvalConfig) => void;

function readPath(source: unknown, path: string): unknown {
	return path.split(".").reduce<unknown>((node, key) => (node && typeof node === "object" ? (node as Record<string, unknown>)[key] : undefined), source);
}

function writePath<T>(source: T, path: string, value: unknown): T {
	const [head, ...rest] = path.split(".");
	const node = (source ?? {}) as Record<string, unknown>;
	return { ...node, [head]: rest.length ? writePath(node[head], rest.join("."), value) : value } as T;
}

const copy = <T,>(value: T): T => (value === undefined ? value : (JSON.parse(JSON.stringify(value)) as T));

/**
 * Restore parts of the evaluation config to their defaults. Each entry is a
 * dotted path ("marks", "pass.sectionMin") and its default value; Undo puts
 * back the previous value of exactly those paths, keeping any other edit.
 */
export function useRestoreEvalDefaults(config: EvalConfig, update: Update) {
	const restoreDefaults = useRestoreDefaults();
	return useCallback(
		(entries: Array<[path: string, value: unknown]>) => {
			const previous = entries.map(([path]) => [path, copy(readPath(config, path))] as const);
			restoreDefaults(
				() => update((current) => entries.reduce((next, [path, value]) => writePath(next, path, copy(value)), current)),
				() => update((current) => previous.reduce((next, [path, value]) => writePath(next, path, value), current)),
			);
		},
		[config, restoreDefaults, update],
	);
}
