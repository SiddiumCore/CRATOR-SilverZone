import { createContext, ReactNode, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import { getGeminiSettings, getSystemPaths, type GeminiSettings, type HandwritingChoice } from "../api/agent";
import { listRuns, type RunEntry } from "../api/platform";
import { getLicence, type LicenceStatus } from "../api/licence";
import { DEFAULT_TEMPLATE_ID } from "./templateSelection";
import { legacyHandwriting, modeFromLegacy, type AiWhen, type HandwritingMode } from "./handwritingMode";

export type Theme = "light" | "dark";
export type ToastKind = "success" | "error" | "info";
export type ToastAction = { label: string; onClick: () => void };
export type Toast = { id: number; kind: ToastKind; title: string; body?: string; action?: ToastAction };

/** Processing performance: the recommended worker count, the computer's maximum, or a count of your own (`workers`). */
export type WorkersMode = "balanced" | "maximum" | "custom";
/** Save results to: replace the folder's previous results, or a new dated folder inside it for each run. */
export type OutputMode = "replace" | "dated";

export type Preferences = {
	templateId: string;
	inputDir: string | null;
	outputDir: string | null;
	formats: string[];
	/** How handwriting is read when the template has handwriting boxes (As set in the template is the default). */
	handwriting: HandwritingChoice;
	/** Offline handwriting on the graphics card when this computer has one CRATOR can use (ADR-059): "auto"
	 * (Automatic, the default) or "off" (always the processor). The card is checked against the processor (ADR-059: what the checks guarantee, and the
	 * one case they cannot rule out). */
	handwritingCard: "auto" | "off";
	workersMode: WorkersMode;
	/** The Custom worker count (null until one is chosen). */
	workers: number | null;
	outputMode: OutputMode;
	/** AI requests at once (handwriting read with AI). */
	infoThreads: number;
	/** Process: read every handwriting box offline, then send only the unsure ones to AI (owner, 1 November 2026). */
	aiUnsureOnly: boolean;
	/** ...and send them to AI by itself when the batch is done (off: Results offers it). */
	aiUnsureAuto: boolean;
	/** How they go when the batch is done: "batch", every sheet's boxes set to AI in a Google batch (half
	 * price, the answers within hours; owner, 9 November 2026), or "now", the unsure sheets at once (full price). */
	aiAfter: "batch" | "now";
	/** Process (SilverZone, 11 November 2026): read the sheets, and/or make JPG copies of the scans in the output
	 * folder's Compressed Files folder (at least one is on). */
	readSheets: boolean;
	compressJpg: boolean;
	/** Process (SilverZone, 14 November 2026): when the batch is done, the scans read go to Processed_files, the
	 * sheets CRATOR could not read to Error_files; null folders: inside the scanned sheets folder. */
	moveScans: boolean;
	processedDir: string | null;
	errorDir: string | null;
	sidebarCollapsed: boolean;
	/** The handwriting rules the stored choice was made under (5: each box as set in the template; 6: the one
	 * choice With AI check / Without AI / Don't read, ADR-067). */
	handwritingRules: number;
	/** Process: the one handwriting choice (ADR-067); `handwriting`, `aiUnsureOnly`, `aiUnsureAuto` and `aiAfter` above
	 * are kept in step with it (lib/handwritingMode.ts) for an older build. */
	handwritingMode: HandwritingMode;
	/** Settings > AI, When AI checks the handwriting: after the reading in one batch (half price), or while reading. */
	aiWhen: AiWhen;
	/** Process: Save JPG copies in (ADR-067); null: Compressed Files in the output folder. */
	copiesDir: string | null;
	/** A saved "Unsure sheets now" became With AI check in the batch: Process says so once (owner, 23 November 2026). */
	handwritingNotice: boolean;
};

/** Round 5: each box is read the way it is set in the template ("template" replaces "ai" and the round-4 "local" default).
 * Round 6 (ADR-067): the one choice With AI check / Without AI / Don't read, made once from the earlier ones. */
export const HANDWRITING_RULES = 6;

export const DEFAULT_PREFS: Preferences = {
	templateId: DEFAULT_TEMPLATE_ID,
	inputDir: null,
	outputDir: null,
	formats: ["csv", "xlsx"],
	handwriting: "template",
	handwritingCard: "auto",
	workersMode: "balanced",
	workers: null,
	outputMode: "replace",
	infoThreads: 8,
	// SilverZone (owner, 9 November 2026: "with this we can set all the boxes to AI by default"): read
	// offline first, then every sheet goes to AI in a Google batch at half price.
	aiUnsureOnly: true,
	aiUnsureAuto: true,
	aiAfter: "batch",
	readSheets: true,
	compressJpg: false,
	// The owner asked for it (14 November 2026): on in this edition.
	moveScans: true,
	processedDir: null,
	errorDir: null,
	sidebarCollapsed: false,
	handwritingRules: HANDWRITING_RULES,
	handwritingMode: "ai",
	aiWhen: "batch",
	copiesDir: null,
	handwritingNotice: false,
};

const PREFS_KEY = "crator-prefs-v2";

/**
 * Stored preferences, brought up to date. Before round 4 handwriting was one
 * switch (`readHandwriting`, off by default) and any stored worker count was
 * used as it was: the switch is not carried over, and a stored count becomes
 * Custom with that count (`checkWorkers`: the provider turns it back into
 * Balanced when it equals the recommendation). Round 4 stored "local"
 * (Offline, its default) or "ai" (every box with AI): both become "template"
 * (As set in the template) once, because "local" was never a deliberate
 * choice and "ai" overrode the boxes set to Offline; a choice made after that
 * is kept. Unknown values fall back to the defaults.
 */
export function migratePreferences(raw: Record<string, unknown>): { prefs: Preferences; checkWorkers: boolean } {
	const prefs = { ...DEFAULT_PREFS, ...raw } as Preferences & { readHandwriting?: unknown; printedReadOnce?: unknown };
	delete prefs.readHandwriting;
	delete prefs.printedReadOnce; // Settings > Printed values read once left with the printed values (ADR-064)
	const rules = typeof raw.handwritingRules === "number" ? raw.handwritingRules : 0;
	if (rules < 5 && (raw.handwriting === "local" || raw.handwriting === "ai")) prefs.handwriting = "template";
	prefs.handwritingRules = HANDWRITING_RULES;
	if (!["template", "local", "off"].includes(prefs.handwriting)) prefs.handwriting = DEFAULT_PREFS.handwriting;
	if (prefs.handwritingCard !== "auto" && prefs.handwritingCard !== "off") prefs.handwritingCard = DEFAULT_PREFS.handwritingCard;
	if (typeof prefs.aiUnsureOnly !== "boolean") prefs.aiUnsureOnly = DEFAULT_PREFS.aiUnsureOnly;
	if (typeof prefs.aiUnsureAuto !== "boolean") prefs.aiUnsureAuto = DEFAULT_PREFS.aiUnsureAuto;
	if (prefs.aiAfter !== "batch" && prefs.aiAfter !== "now") prefs.aiAfter = DEFAULT_PREFS.aiAfter;
	if (rules < 6) {
		// Once: the earlier screens' choice becomes the one choice, with the same run (ADR-067; "Unsure sheets now" said once).
		const made = modeFromLegacy(prefs);
		prefs.handwritingMode = made.mode;
		prefs.aiWhen = made.aiWhen;
		prefs.handwritingNotice = made.notice;
	} else {
		if (!["ai", "computer", "off"].includes(prefs.handwritingMode)) prefs.handwritingMode = DEFAULT_PREFS.handwritingMode;
		if (prefs.aiWhen !== "batch" && prefs.aiWhen !== "now") prefs.aiWhen = DEFAULT_PREFS.aiWhen;
		if (typeof prefs.handwritingNotice !== "boolean") prefs.handwritingNotice = false;
	}
	Object.assign(prefs, legacyHandwriting(prefs.handwritingMode, prefs.aiWhen));
	if (typeof prefs.copiesDir !== "string" || !prefs.copiesDir) prefs.copiesDir = null;
	if (typeof prefs.readSheets !== "boolean") prefs.readSheets = DEFAULT_PREFS.readSheets;
	if (typeof prefs.compressJpg !== "boolean") prefs.compressJpg = DEFAULT_PREFS.compressJpg;
	if (!prefs.readSheets && !prefs.compressJpg) prefs.readSheets = true;
	if (typeof prefs.moveScans !== "boolean") prefs.moveScans = DEFAULT_PREFS.moveScans;
	if (typeof prefs.processedDir !== "string" || !prefs.processedDir) prefs.processedDir = null;
	if (typeof prefs.errorDir !== "string" || !prefs.errorDir) prefs.errorDir = null;
	if (prefs.workers !== null && (typeof prefs.workers !== "number" || !Number.isFinite(prefs.workers) || prefs.workers < 1)) prefs.workers = null;
	let checkWorkers = false;
	if (!("workersMode" in raw)) {
		prefs.workersMode = prefs.workers === null ? "balanced" : "custom";
		checkWorkers = prefs.workersMode === "custom";
	} else if (!["balanced", "maximum", "custom"].includes(prefs.workersMode)) {
		prefs.workersMode = DEFAULT_PREFS.workersMode;
	}
	if (!["replace", "dated"].includes(prefs.outputMode)) prefs.outputMode = DEFAULT_PREFS.outputMode;
	return { prefs, checkWorkers };
}

/** The stored preferences, brought up to date. Pure (React may call it twice): the provider saves a migration. */
function readPreferences(): { prefs: Preferences; checkWorkers: boolean; migrated: boolean } {
	try {
		const raw = window.localStorage.getItem(PREFS_KEY);
		const parsed = raw ? JSON.parse(raw) : null;
		if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) return { prefs: { ...DEFAULT_PREFS }, checkWorkers: false, migrated: false };
		return { ...migratePreferences(parsed), migrated: !("workersMode" in parsed) || "readHandwriting" in parsed || parsed.handwritingRules !== HANDWRITING_RULES };
	} catch {
		return { prefs: { ...DEFAULT_PREFS }, checkWorkers: false, migrated: false };
	}
}

/** Whether handwriting can be read with AI on this computer (an AI key is set up; GET /gemini/settings). */
export type AiStatus = { loaded: boolean; configured: boolean; settings: GeminiSettings | null };

function writeStorage(key: string, value: unknown) {
	try {
		window.localStorage.setItem(key, JSON.stringify(value));
	} catch {
		/* private mode / blocked storage: preferences are a convenience only */
	}
}

type AppContextValue = {
	licence: LicenceStatus | null;
	refreshLicenceStatus: () => Promise<void>;
	theme: Theme;
	setTheme: (theme: Theme) => void;
	prefs: Preferences;
	setPrefs: (patch: Partial<Preferences>) => void;
	toasts: Toast[];
	/** `action` adds one button (e.g. Undo) to the toast; it closes the toast when used. */
	toast: (kind: ToastKind, title: string, body?: string, action?: ToastAction) => void;
	dismissToast: (id: number) => void;
	platform: string;
	setPlatform: (platform: string) => void;
	/** Sidebar badge: sheets to review (review + error) in the most recent run of the results list. */
	reviewCount: number;
	/** Shows a count right away (a run just finished), then confirms it from the results list. */
	setReviewCount: (count: number) => void;
	/** Re-reads the badge from the results list (GET /api/runs). Bursts of calls make one request. */
	refreshReviewCount: () => void;
	/** Sets the badge from a results list the caller already loaded. */
	syncReviewCount: (runs: RunEntry[]) => void;
	/** AI handwriting: set up (a key exists) or not. Read at start, when the window gets focus, and by screens that need it fresh. */
	ai: AiStatus;
	/** Reads the AI status again (on Windows the key file can change outside CRATOR). */
	refreshAi: () => void;
	/** Sets the AI status from an answer the caller already has (Settings saved or removed a key). */
	setAiSettings: (settings: GeminiSettings) => void;
};

/**
 * The badge follows the most recent run in the results list. Result folders
 * that were deleted or removed from the list drop out of it, so the badge
 * never counts results that are gone; with no runs it is 0 (hidden).
 */
export function reviewCountOf(runs: RunEntry[]): number {
	const latest = runs[0];
	if (!latest?.counts) return 0;
	return Math.max(0, (latest.counts.review ?? 0) + (latest.counts.error ?? 0));
}

const AppContext = createContext<AppContextValue | null>(null);

function initialTheme(): Theme {
	try {
		const stored = window.localStorage.getItem("crator-theme");
		if (stored === "light" || stored === "dark") return stored;
	} catch {
		/* ignore */
	}
	return window.matchMedia?.("(prefers-color-scheme: dark)").matches ? "dark" : "light";
}

export function AppProvider({ children }: { children: ReactNode }) {
	const [licence, setLicence] = useState<LicenceStatus | null>(null);
	const licenceRequest = useRef(0);
	const refreshLicenceStatus = useCallback(async () => {
		const id = ++licenceRequest.current;
		try {
			const status = await getLicence();
			if (id === licenceRequest.current) setLicence(status);
		} catch { /* Keep the last status while the agent reconnects. */ }
	}, []);
	useEffect(() => {
		void refreshLicenceStatus();
		const timer = window.setInterval(() => void refreshLicenceStatus(), 60000);
		return () => { licenceRequest.current++; window.clearInterval(timer); };
	}, [refreshLicenceStatus]);
	useEffect(() => {
		if (licence?.state !== "checking") return;
		const timer = window.setTimeout(() => void refreshLicenceStatus(), 1000);
		return () => window.clearTimeout(timer);
	}, [licence, refreshLicenceStatus]);
	const [theme, setThemeState] = useState<Theme>(initialTheme);
	const [initial] = useState(readPreferences);
	const [prefs, setPrefsState] = useState<Preferences>(initial.prefs);
	const [ai, setAi] = useState<AiStatus>({ loaded: false, configured: false, settings: null });
	const [toasts, setToasts] = useState<Toast[]>([]);
	const [platform, setPlatform] = useState("windows");
	const [reviewCount, setReviewCountState] = useState(0);
	const nextId = useRef(1);
	const reviewRefresh = useRef<{ timer?: number; running: boolean; again: boolean }>({ running: false, again: false });

	const refreshReviewCount = useCallback(() => {
		const state = reviewRefresh.current;
		window.clearTimeout(state.timer);
		const run = async () => {
			if (state.running) {
				state.again = true; // one more read once the current one answers
				return;
			}
			state.running = true;
			try {
				const { runs } = await listRuns();
				setReviewCountState(reviewCountOf(runs));
			} catch {
				/* agent busy or offline: keep the last count */
			} finally {
				state.running = false;
				if (state.again) {
					state.again = false;
					void run();
				}
			}
		};
		state.timer = window.setTimeout(() => void run(), 250);
	}, []);

	const syncReviewCount = useCallback((runs: RunEntry[]) => setReviewCountState(reviewCountOf(runs)), []);

	const setReviewCount = useCallback(
		(count: number) => {
			setReviewCountState(Math.max(0, count));
			refreshReviewCount();
		},
		[refreshReviewCount],
	);

	useEffect(() => () => window.clearTimeout(reviewRefresh.current.timer), []);

	useEffect(() => {
		document.documentElement.dataset.theme = theme;
		try {
			window.localStorage.setItem("crator-theme", theme);
		} catch {
			/* ignore */
		}
	}, [theme]);

	const setPrefs = useCallback((patch: Partial<Preferences>) => {
		setPrefsState((current) => {
			let next = { ...current, ...patch };
			// The earlier screens' fields follow the one handwriting choice (an older build does the same run).
			if ("handwritingMode" in patch || "aiWhen" in patch) next = { ...next, ...legacyHandwriting(next.handwritingMode, next.aiWhen) };
			writeStorage(PREFS_KEY, next);
			return next;
		});
	}, []);

	// Save preferences brought up to date from an earlier version (once).
	useEffect(() => {
		if (initial.migrated) writeStorage(PREFS_KEY, initial.prefs);
	}, [initial]);

	// A worker count stored before round 4 that equals the recommendation was never
	// really chosen (the old screen saved whatever the stepper showed): Balanced.
	useEffect(() => {
		if (!initial.checkWorkers) return;
		getSystemPaths(false, false)
			.then((caps) => {
				const recommended = Math.min(caps.max_omr_threads, caps.recommended_omr_threads);
				setPrefsState((current) => {
					if (current.workersMode !== "custom" || current.workers !== recommended) return current;
					const next = { ...current, workersMode: "balanced" as const, workers: null };
					writeStorage(PREFS_KEY, next);
					return next;
				});
			})
			.catch(() => void 0);
	}, [initial.checkWorkers]);

	const aiRequest = useRef(0);
	const refreshAi = useCallback(() => {
		const id = ++aiRequest.current;
		getGeminiSettings()
			.then((settings) => {
				if (id === aiRequest.current) setAi({ loaded: true, configured: Boolean(settings.configured), settings });
			})
			.catch(() => {
				// Agent busy or offline: keep what is known (an unknown status counts as not set up).
				if (id === aiRequest.current) setAi((current) => (current.loaded ? current : { loaded: true, configured: false, settings: null }));
			});
	}, []);
	const setAiSettings = useCallback((settings: GeminiSettings) => {
		aiRequest.current++;
		setAi({ loaded: true, configured: Boolean(settings.configured), settings });
	}, []);

	// On Windows the key file can change outside CRATOR: read the status again when the window gets focus.
	useEffect(() => {
		refreshAi();
		let last = Date.now();
		const onFocus = () => {
			if (Date.now() - last < 3000) return;
			last = Date.now();
			refreshAi();
		};
		window.addEventListener("focus", onFocus);
		return () => window.removeEventListener("focus", onFocus);
	}, [refreshAi]);

	const dismissToast = useCallback((id: number) => {
		setToasts((current) => current.filter((item) => item.id !== id));
	}, []);

	const toast = useCallback(
		(kind: ToastKind, title: string, body?: string, action?: ToastAction) => {
			const id = nextId.current++;
			setToasts((current) => [...current.slice(-3), { id, kind, title, body, action }]);
			// A toast with an action (Undo) stays a little longer so it can be used.
			window.setTimeout(() => dismissToast(id), kind === "error" ? 8000 : action ? 7000 : 4200);
		},
		[dismissToast],
	);

	const value = useMemo(
		() => ({ licence, refreshLicenceStatus, theme, setTheme: setThemeState, prefs, setPrefs, toasts, toast, dismissToast, platform, setPlatform, reviewCount, setReviewCount, refreshReviewCount, syncReviewCount, ai, refreshAi, setAiSettings }),
		[licence, refreshLicenceStatus, theme, prefs, setPrefs, toasts, toast, dismissToast, platform, reviewCount, setReviewCount, refreshReviewCount, syncReviewCount, ai, refreshAi, setAiSettings],
	);
	return <AppContext.Provider value={value}>{children}</AppContext.Provider>;
}

export function useApp(): AppContextValue {
	const value = useContext(AppContext);
	if (!value) throw new Error("useApp must be used inside AppProvider");
	return value;
}

/** Poll an async loader every `intervalMs` while `active`. */
export function usePolling(fn: () => Promise<void> | void, intervalMs: number, active: boolean) {
	const saved = useRef(fn);
	saved.current = fn;
	useEffect(() => {
		if (!active) return;
		let cancelled = false;
		let timer: number | undefined;
		const tick = async () => {
			try {
				await saved.current();
			} finally {
				if (!cancelled) timer = window.setTimeout(tick, intervalMs);
			}
		};
		void tick();
		return () => {
			cancelled = true;
			if (timer !== undefined) window.clearTimeout(timer);
		};
	}, [intervalMs, active]);
}

export const numberFormat = new Intl.NumberFormat();
export function formatNumber(value: number | null | undefined, digits = 0): string {
	if (value === null || value === undefined || !Number.isFinite(value)) return "-";
	return new Intl.NumberFormat(undefined, { maximumFractionDigits: digits, minimumFractionDigits: digits }).format(value);
}

export function formatDuration(seconds: number | null | undefined): string {
	if (seconds === null || seconds === undefined || !Number.isFinite(seconds)) return "-";
	// Round once, then split, so 59.6 s is "1m 00s" (never "60s" or "1m 60s").
	const total = Math.max(0, Math.round(seconds));
	if (total < 60) return `${total}s`;
	const minutes = Math.floor(total / 60);
	const rest = total % 60;
	if (minutes < 60) return `${minutes}m ${rest.toString().padStart(2, "0")}s`;
	return `${Math.floor(minutes / 60)}h ${(minutes % 60).toString().padStart(2, "0")}m`;
}

export function formatDate(value: string | number | null | undefined): string {
	if (!value) return "-";
	const date = typeof value === "number" ? new Date(value * 1000) : new Date(value);
	if (Number.isNaN(date.getTime())) return "-";
	return new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" }).format(date);
}

/** Middle-truncate long paths so the distinguishing tail stays visible. */
export function middleTruncate(text: string, max = 56): string {
	if (!text || text.length <= max) return text;
	const keep = Math.floor((max - 1) / 2);
	return `${text.slice(0, keep)}…${text.slice(text.length - keep)}`;
}
