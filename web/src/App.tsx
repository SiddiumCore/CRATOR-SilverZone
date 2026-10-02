import { ReactNode, useEffect, useState } from "react";
import {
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
import { BASE } from "./api/http";
import { getMeta } from "./api/platform";
import { UpdaterControl } from "./components/Updater";
import { navigate, useRoute } from "./lib/router";
import { AppProvider, useApp } from "./lib/store";
import { EvaluatePage } from "./pages/EvaluatePage";
import { ProcessPage } from "./pages/ProcessPage";
import { ResultsPage } from "./pages/ResultsPage";
import { SettingsPage } from "./pages/SettingsPage";
import { TemplatesPage } from "./pages/TemplatesPage";
import { ToolsPage } from "./pages/ToolsPage";
import { ConfirmProvider, IconButton, ToastStack, useConfirm } from "./ui";

const WINDOWS_ZIP_URL = "https://github.com/SiddiumCore/OMR/releases/latest/download/CRATOR.zip";
const MAC_ZIP_URL = "https://github.com/SiddiumCore/OMR/releases/latest/download/CRATOR-macOS-arm64.zip";
const UI_BUILD_ID = "crator-generic-2026-10";

type NavEntry = { key: string; label: string; icon: ReactNode };
const PRIMARY_NAV: NavEntry[] = [
	{ key: "process", label: "Process", icon: <Play size={18} /> },
	{ key: "results", label: "Results", icon: <ListChecks size={18} /> },
	{ key: "evaluate", label: "Evaluate", icon: <ChartBar size={18} /> },
	{ key: "templates", label: "Templates", icon: <SquaresFour size={18} /> },
];
const SECONDARY_NAV: NavEntry[] = [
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
	useEffect(() => {
		let cancelled = false;
		const check = async () => {
			let next: "ok" | "down" = "down";
			try {
				const response = await fetch(`${BASE}/health`);
				next = response.ok ? "ok" : "down";
			} catch {
				next = "down";
			}
			if (!cancelled) setStatus((current) => (current === next ? current : next));
		};
		void check();
		const timer = window.setInterval(check, 3000);
		return () => {
			cancelled = true;
			window.clearInterval(timer);
		};
	}, []);
	return [status, setStatus] as const;
}

function Shell() {
	const route = useRoute();
	const { theme, setTheme, prefs, setPrefs, setPlatform, reviewCount } = useApp();
	const confirm = useConfirm();
	const [agent, setAgent] = useAgentHealth();
	const page = route.path[0] ?? "process";

	useEffect(() => {
		if (agent !== "ok") return;
		getMeta()
			.then((meta) => setPlatform(meta.platform))
			.catch(() => void 0);
	}, [agent, setPlatform]);

	if (agent === "down") return <Offline />;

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
			data-tip-side="right"
		>
			<span className="nav-icon">{entry.icon}</span>
			<span className="nav-label">{entry.label}</span>
			{entry.key === "results" && reviewCount > 0 && <span className="nav-count">{reviewCount}</span>}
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
			<main className="main">{content}</main>
			<ToastStack />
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
						<p className="small muted">Apple silicon only, macOS 26 or later. Extract, then open CRATOR.app.</p>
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
