import { Component, ErrorInfo, lazy, ReactNode, Suspense, useEffect, useRef, useState } from "react";
import {
	BookOpen,
	CaretDoubleLeft,
	CaretDoubleRight,
	ChartBar,
	Gear,
	ListChecks,
	Moon,
	Play,
	Power,
	SquaresFour,
	Sun,
	Toolbox,
} from "@phosphor-icons/react";
import { shutdownAgent } from "./api/agent";
import { heartbeat, uiCrashed } from "./api/usage";
import { BASE } from "./api/http";
import { getMeta } from "./api/platform";
import { UpdaterControl } from "./components/Updater";
import { LicenceBanner, LicenceUI } from "./components/Licence";
import { guideChapterFor, guideHref, guideOpensInNewTab, trackGuideReturn } from "./guide/GuideLink";
import { navigate, useRoute } from "./lib/router";
import { AppProvider, formatNumber, useApp } from "./lib/store";
import { EvaluatePage } from "./pages/EvaluatePage";
import { ProcessPage } from "./pages/ProcessPage";
import { ResultsPage } from "./pages/ResultsPage";
import { SettingsPage } from "./pages/SettingsPage";
import { TemplatesPage } from "./pages/TemplatesPage";
import { ToolsPage } from "./pages/ToolsPage";
import { ConfirmProvider, IconButton, ToastStack, useConfirm } from "./ui";
import { TooltipLayer } from "./ui/TooltipLayer";

const WINDOWS_ZIP_URL = "https://github.com/SiddiumCore/CRATOR-SilverZone/releases/latest/download/CRATOR.zip";
const MAC_ZIP_URL = "https://github.com/SiddiumCore/CRATOR-SilverZone/releases/latest/download/CRATOR-macOS-arm64.zip";
const UI_BUILD_ID = "crator-generic-2026-10";

// The guide (chapters, search, screenshots) is its own chunk: it loads the first time it opens.
const GuidePage = lazy(() => import("./guide/GuidePage").then((module) => ({ default: module.GuidePage })));

type NavEntry = { key: string; label: string; icon: ReactNode; keys?: string };
const PRIMARY_NAV: NavEntry[] = [
	{ key: "process", label: "Process", icon: <Play size={18} /> },
	{ key: "results", label: "Results", icon: <ListChecks size={18} /> },
	{ key: "evaluate", label: "Evaluate", icon: <ChartBar size={18} /> },
	{ key: "templates", label: "Templates", icon: <SquaresFour size={18} /> },
];
const SECONDARY_NAV: NavEntry[] = [
	{ key: "guide", label: "Guide", icon: <BookOpen size={18} />, keys: "F1" },
	{ key: "tools", label: "Tools", icon: <Toolbox size={18} /> },
	{ key: "settings", label: "Settings", icon: <Gear size={18} /> },
];

function detectClientPlatform() {
	const platform = `${window.navigator.platform} ${window.navigator.userAgent}`.toLowerCase();
	if (platform.includes("win")) return "windows";
	if (platform.includes("mac")) return "macos";
	return "other";
}

function useAgentHealth() {
	const [status, setStatus] = useState<"unknown" | "ok" | "down">("unknown");
	const [everConnected, setEverConnected] = useState(false);
	const connectedOnce = useRef(false);
	useEffect(() => {
		let cancelled = false;
		let failures = 0;
		const check = async () => {
			let ok = false;
			try {
				const response = await fetch(`${BASE}/health`);
				ok = response.ok;
			} catch {
				ok = false;
			}
			if (cancelled) return;
			if (ok) {
				failures = 0;
				if (!connectedOnce.current) {
					connectedOnce.current = true;
					setEverConnected(true);
				}
				setStatus((current) => (current === "ok" ? current : "ok"));
				return;
			}
			// Once connected, two misses in a row before declaring the agent down:
			// a busy agent (large export, PDF render) can miss one 3-second check.
			failures += 1;
			if (!connectedOnce.current || failures >= 2) setStatus((current) => (current === "down" ? current : "down"));
		};
		void check();
		const timer = window.setInterval(check, 3000);
		return () => {
			cancelled = true;
			window.clearInterval(timer);
		};
	}, []);
	return [status, setStatus, everConnected] as const;
}

function Shell() {
	const route = useRoute();
	const { theme, setTheme, prefs, setPrefs, setPlatform, reviewCount, refreshReviewCount, licence } = useApp();
	const confirm = useConfirm();
	const [agent, setAgent, everConnected] = useAgentHealth();
	const [exited, setExited] = useState(false);
	const page = route.path[0] ?? "process";
	const routePath = useRef(route.path);
	routePath.current = route.path;
	const routeQuery = useRef(route.query);
	routeQuery.current = route.query;
    useEffect(() => {
        if (!licence?.enforced) return;
        const beat = () => { if (document.visibilityState === "visible") void heartbeat().catch(() => void 0); };
        const crash = () => { void uiCrashed().catch(() => void 0); };
        const timer = window.setInterval(beat, 60000);
        window.addEventListener("error", crash);
        window.addEventListener("unhandledrejection", crash);
        return () => {
            window.clearInterval(timer);
            window.removeEventListener("error", crash);
            window.removeEventListener("unhandledrejection", crash);
        };
    }, [licence?.enforced]);
	// Remember the screen the guide was opened from (Esc in the guide returns there).
	const lastHash = useRef(window.location.hash);
	useEffect(() => {
		trackGuideReturn(lastHash.current, window.location.hash);
		lastHash.current = window.location.hash;
	}, [route]);

	// F1 opens the guide at the chapter for this screen (never the browser's own help page).
	// Capture phase: it works even where a screen stops key events from bubbling.
	useEffect(() => {
		const onKey = (event: KeyboardEvent) => {
			if (event.key !== "F1" || event.ctrlKey || event.metaKey || event.altKey) return;
			event.preventDefault();
			if (event.repeat) return;
			const path = routePath.current;
			if (path[0] === "guide") {
				document.querySelector<HTMLInputElement>(".gd-search-input")?.focus();
				return;
			}
			// Editors and the answer key keep their (possibly unsaved) work: the guide opens in a new tab.
			if (guideOpensInNewTab(path, routeQuery.current)) window.open(guideHref(guideChapterFor(path)), "_blank", "noopener");
			else window.location.hash = guideHref(guideChapterFor(path));
		};
		window.addEventListener("keydown", onKey, true);
		return () => window.removeEventListener("keydown", onKey, true);
	}, []);

	// While reconnecting, the page behind the overlay must not take keys or clicks.
	useEffect(() => {
		const targets = document.querySelectorAll(".app > aside, .app > main");
		targets.forEach((node) => (agent === "down" ? node.setAttribute("inert", "") : node.removeAttribute("inert")));
	}, [agent]);

	useEffect(() => {
		if (agent !== "ok") return;
		getMeta()
			.then((meta) => setPlatform(meta.platform))
			.catch(() => void 0);
	}, [agent, setPlatform]);

	// Results badge: read it when the agent is (re)connected, and again when the
	// window gets focus (result folders may have been deleted meanwhile). No polling.
	useEffect(() => {
		if (agent !== "ok") return;
		refreshReviewCount();
		window.addEventListener("focus", refreshReviewCount);
		return () => window.removeEventListener("focus", refreshReviewCount);
	}, [agent, refreshReviewCount]);

	// Never unmount the app after a connection drop: designer, drawer and
	// evaluation screens hold unsaved work. Only a first visit without an agent
	// shows the full start-CRATOR page.
	// After Exit CRATOR this tab stays closed: started again, CRATOR opens a new tab, and this one coming
	// back to life as well made two CRATOR tabs (owner, 10 November 2026: "No multiple open browser popups").
	if (exited) return <Closed />;
	if (agent === "down" && !everConnected) return <Offline />;

	const exit = async () => {
		const ok = await confirm({
			title: "Exit CRATOR?",
			body: "This stops the local CRATOR agent and any processing that is running.",
			confirmLabel: "Exit CRATOR",
			danger: true,
		});
		if (!ok) return;
		try {
			await shutdownAgent();
		} catch {
			/* the agent may close before answering */
		}
		setExited(true);
		setAgent("down");
	};

	const navButton = (entry: NavEntry) => (
		<button
			key={entry.key}
			type="button"
			className="nav-item"
			aria-current={page === entry.key ? "page" : undefined}
			onClick={() => navigate(entry.key)}
			data-tip={prefs.sidebarCollapsed ? entry.label : undefined}
			data-tip-key={prefs.sidebarCollapsed ? entry.keys : undefined}
			data-tip-side="right"
			aria-keyshortcuts={entry.keys}
		>
			<span className="nav-icon">{entry.icon}</span>
			<span className="nav-label">{entry.label}</span>
			{entry.keys && (
				<kbd className="nav-key" aria-hidden>
					{entry.keys}
				</kbd>
			)}
			{entry.key === "results" && reviewCount > 0 && (
				<span className="nav-count" data-tip={`${formatNumber(reviewCount)} ${reviewCount === 1 ? "sheet needs" : "sheets need"} review`} data-tip-desc="In the most recent results." data-tip-side="right">
					{formatNumber(reviewCount)}
				</span>
			)}
			<span className="nav-bubble" aria-hidden />
		</button>
	);

	let content: ReactNode;
	switch (page) {
		case "results":
			content = <ResultsPage route={route} />;
			break;
		case "evaluate":
			content = <EvaluatePage route={route} />;
			break;
		case "templates":
			content = <TemplatesPage route={route} />;
			break;
		case "tools":
			content = <ToolsPage />;
			break;
		case "settings":
			content = <SettingsPage />;
			break;
		case "guide":
			content = (
				<Suspense
					fallback={
						<div className="page">
							<div className="empty" role="status" aria-label="Loading the guide">
								<span className="spinner" aria-hidden />
							</div>
						</div>
					}
				>
					<GuidePage route={route} />
				</Suspense>
			);
			break;
		default:
			content = <ProcessPage route={route} />;
	}

	return (
		<div className={`app ${prefs.sidebarCollapsed ? "collapsed" : ""}`} data-build={UI_BUILD_ID}>
			<aside className="sidebar">
				<div className="brand">
					<img src="./logo.png" alt="" />
					<div className="brand-text col" style={{ gap: 0 }}>
						<span className="brand-name">CRATOR</span>
						<span className="brand-sub">OMR studio</span>
					</div>
				</div>
				<nav className="nav" aria-label="Main">
					{PRIMARY_NAV.map(navButton)}
					<div className="nav-section-label">More</div>
					{SECONDARY_NAV.map(navButton)}
				</nav>
				<div className="sidebar-footer">
					<UpdaterControl onConnectionLost={() => setAgent("unknown")} />
					<div className="row between">
						<div className={`agent-status ${agent === "ok" ? "" : "down"}`}>
							<span className="dot" aria-hidden />
							<span className="hide-collapsed">{agent === "ok" ? "Agent connected" : "Connecting"}</span>
						</div>
						<div className="row" style={{ gap: 2 }}>
							<IconButton label={theme === "dark" ? "Light theme" : "Dark theme"} size="sm" onClick={() => setTheme(theme === "dark" ? "light" : "dark")} tipSide="top">
								{theme === "dark" ? <Sun size={15} /> : <Moon size={15} />}
							</IconButton>
							<IconButton label="Exit CRATOR" size="sm" onClick={exit} className="hide-collapsed">
								<Power size={15} />
							</IconButton>
							<IconButton label={prefs.sidebarCollapsed ? "Expand sidebar" : "Collapse sidebar"} size="sm" onClick={() => setPrefs({ sidebarCollapsed: !prefs.sidebarCollapsed })}>
								{prefs.sidebarCollapsed ? <CaretDoubleRight size={14} /> : <CaretDoubleLeft size={14} />}
							</IconButton>
						</div>
					</div>
				</div>
			</aside>
			<main className="main">
				<LicenceBanner />
				<ScreenBoundary key={page} telemetry={!!licence?.enforced}>{content}</ScreenBoundary>
			</main>
			{agent === "down" && (
				<div className="reconnect-overlay" role="alertdialog" aria-live="assertive" aria-label="Connection lost">
					<div className="reconnect-card">
						<span className="spinner" aria-hidden />
						<div className="col" style={{ gap: 2 }}>
							<strong>Reconnecting to CRATOR…</strong>
							<span className="small muted">The local agent stopped answering. Your unsaved work on this page is kept; it continues as soon as CRATOR is back.</span>
						</div>
					</div>
				</div>
			)}
			<ToastStack />
			<LicenceUI />
			<TooltipLayer />
		</div>
	);
}

/** Keeps one screen's crash from blanking the whole app (sidebar stays usable). */
class ScreenBoundary extends Component<{ children: ReactNode; telemetry: boolean }, { error: Error | null }> {
	state: { error: Error | null } = { error: null };

	static getDerivedStateFromError(error: Error) {
		return { error };
	}

	componentDidCatch(error: Error, info: ErrorInfo) {
		console.error("Screen crashed", error, info.componentStack);
		if (this.props.telemetry) void uiCrashed().catch(() => void 0);
	}

	render() {
		if (!this.state.error) return this.props.children;
		return (
			<div className="page">
				<div className="page-inner narrow">
					<div className="notice error" role="alert">
						<div className="grow col" style={{ gap: 6 }}>
							<strong>This screen ran into a problem</strong>
							<span className="small">{this.state.error.message}</span>
							<span className="small muted">Your files and saved work are safe. Reload to continue, or pick another screen in the sidebar.</span>
						</div>
						<button type="button" className="btn sm" onClick={() => window.location.reload()}>
							Reload
						</button>
					</div>
				</div>
			</div>
		);
	}
}

/** After Exit CRATOR: this tab does not reconnect (starting CRATOR again opens a new tab). */
function Closed() {
	return (
		<div className="offline">
			<div className="offline-card">
				<div className="row gap-3">
					<img src="./logo.png" alt="" width={44} height={44} />
					<div className="col" style={{ gap: 2 }}>
						<h1>CRATOR is closed</h1>
						<p className="muted">You can close this tab. When you start CRATOR again, it opens in a new tab.</p>
					</div>
				</div>
				<div className="row gap-2">
					<button type="button" className="btn sm" onClick={() => window.location.reload()}>
						Use this tab again
					</button>
					<span className="small muted">After starting CRATOR again, if you would rather keep working here.</span>
				</div>
			</div>
		</div>
	);
}

function Offline() {
	const platform = detectClientPlatform();
	return (
		<div className="offline">
			<div className="offline-card">
				<div className="row gap-3">
					<img src="./logo.png" alt="" width={44} height={44} />
					<div className="col" style={{ gap: 2 }}>
						<h1>Start CRATOR on this computer</h1>
						<p className="muted">The local CRATOR agent is not running. Download it, run it, and keep this page open. It reconnects automatically.</p>
					</div>
				</div>
				<div className="download-grid">
					<div className={`download-card ${platform === "windows" ? "suggested" : ""}`}>
						<h2>Windows</h2>
						<p className="small muted">Extract the ZIP, then run CRATOR.exe.</p>
						<a className="btn primary" href={WINDOWS_ZIP_URL} download>
							Download for Windows
						</a>
					</div>
					<div className={`download-card ${platform === "macos" ? "suggested" : ""}`}>
						<h2>macOS</h2>
						<p className="small muted">Apple silicon (M1 or newer), macOS 14 or later. Open the ZIP, move OMR CRATOR to Applications, then open it.</p>
						<a className="btn primary" href={MAC_ZIP_URL} download>
							Download for macOS
						</a>
					</div>
				</div>
			</div>
		</div>
	);
}

export function App() {
	return (
		<AppProvider>
			<ConfirmProvider>
				<Shell />
			</ConfirmProvider>
		</AppProvider>
	);
}
