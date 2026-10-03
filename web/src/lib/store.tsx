import { createContext, ReactNode, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";

export type Theme = "light" | "dark";
export type ToastKind = "success" | "error" | "info";
export type Toast = { id: number; kind: ToastKind; title: string; body?: string };

export type Preferences = {
	templateId: string;
	inputDir: string | null;
	outputDir: string | null;
	formats: string[];
	readHandwriting: boolean;
	workers: number | null;
	infoThreads: number;
	sidebarCollapsed: boolean;
};

const DEFAULT_PREFS: Preferences = {
	templateId: "silverzone-olympiad",
	inputDir: null,
	outputDir: null,
	formats: ["csv", "xlsx"],
	readHandwriting: false,
	workers: null,
	infoThreads: 8,
	sidebarCollapsed: false,
};

function readStorage<T>(key: string, fallback: T): T {
	try {
		const raw = window.localStorage.getItem(key);
		if (!raw) return fallback;
		return { ...fallback, ...JSON.parse(raw) };
	} catch {
		return fallback;
	}
}

function writeStorage(key: string, value: unknown) {
	try {
		window.localStorage.setItem(key, JSON.stringify(value));
	} catch {
		/* private mode / blocked storage: preferences are a convenience only */
	}
}

type AppContextValue = {
	theme: Theme;
	setTheme: (theme: Theme) => void;
	prefs: Preferences;
	setPrefs: (patch: Partial<Preferences>) => void;
	toasts: Toast[];
	toast: (kind: ToastKind, title: string, body?: string) => void;
	dismissToast: (id: number) => void;
	platform: string;
	setPlatform: (platform: string) => void;
	reviewCount: number;
	setReviewCount: (count: number) => void;
};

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
	const [theme, setThemeState] = useState<Theme>(initialTheme);
	const [prefs, setPrefsState] = useState<Preferences>(() => readStorage("crator-prefs-v2", DEFAULT_PREFS));
	const [toasts, setToasts] = useState<Toast[]>([]);
	const [platform, setPlatform] = useState("windows");
	const [reviewCount, setReviewCount] = useState(0);
	const nextId = useRef(1);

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
			const next = { ...current, ...patch };
			writeStorage("crator-prefs-v2", next);
			return next;
		});
	}, []);

	const dismissToast = useCallback((id: number) => {
		setToasts((current) => current.filter((item) => item.id !== id));
	}, []);

	const toast = useCallback(
		(kind: ToastKind, title: string, body?: string) => {
			const id = nextId.current++;
			setToasts((current) => [...current.slice(-3), { id, kind, title, body }]);
			window.setTimeout(() => dismissToast(id), kind === "error" ? 8000 : 4200);
		},
		[dismissToast],
	);

	const value = useMemo(
		() => ({ theme, setTheme: setThemeState, prefs, setPrefs, toasts, toast, dismissToast, platform, setPlatform, reviewCount, setReviewCount }),
		[theme, prefs, setPrefs, toasts, toast, dismissToast, platform, reviewCount],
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
