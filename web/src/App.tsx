import { useEffect, useState } from "react";
import { checkForUpdates, getUpdaterStatus, installUpdate, shutdownAgent, type UpdaterStatus } from "./api/agent";
import { Run } from "./pages/Run";

const WINDOWS_ZIP_URL = "https://github.com/SiddiumCore/OMR/releases/latest/download/CRATOR.zip";
const MAC_ZIP_URL = "https://github.com/SiddiumCore/OMR/releases/latest/download/CRATOR-macOS-arm64.zip";
const UI_BUILD_ID = "crator-dual-platform-updates-2026-09-17";

function detectClientPlatform() {
	const platform = `${window.navigator.platform} ${window.navigator.userAgent}`.toLowerCase();
	if (platform.includes("win")) return "windows";
	if (platform.includes("mac")) return "macos";
	return "other";
}

const wait = (ms: number) => new Promise((resolve) => window.setTimeout(resolve, ms));

const updateFailed = (status: UpdaterStatus) => status.state === "failed" || status.state === "rolled_back";
const updateFinished = (status: UpdaterStatus) =>
	status.state === "downloaded" || status.state === "updated" || updateFailed(status);

function formatUpdateBytes(value?: number) {
	const bytes = Math.max(0, Number(value) || 0);
	if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} KB`;
	return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function updateDialogText(status: UpdaterStatus) {
	const version = status.latestVersion ? ` v${status.latestVersion}` : "";
	switch (status.state) {
		case "downloading": {
			const percent = Math.min(100, Math.max(0, Number(status.downloadPercent) || 0));
			return {
				title: `Updating CRATOR${version}`,
				stage: `Downloading update - ${percent.toFixed(1)}%`,
				detail: `${formatUpdateBytes(status.bytesDownloaded)} of ${formatUpdateBytes(status.assetSize)}. Keep CRATOR open.`,
			};
		}
		case "validating":
			return { title: `Updating CRATOR${version}`, stage: "Verifying the downloaded update...", detail: "Checking the SHA-256 digest, contents, and version before installation." };
		case "ready":
			return { title: `Updating CRATOR${version}`, stage: "Download verified. Preparing installation...", detail: "CRATOR will close and restart automatically." };
		case "downloaded":
			return {
				title: `CRATOR${version} is ready to install`,
				stage: status.archiveOpened
					? "The verified macOS ZIP was saved in Downloads and opened."
					: "The verified macOS ZIP was saved in Downloads.",
				detail: status.message || "Quit CRATOR, extract the ZIP, and replace CRATOR.app in Applications.",
			};
		case "installing":
			return { title: `Updating CRATOR${version}`, stage: "Installing update and restarting CRATOR...", detail: "Keep this browser window open. Your Gemini config, inputs, and outputs are preserved." };
		case "updated":
			return { title: "Update complete", stage: `CRATOR${version} is ready.`, detail: "Reconnecting to the updated console..." };
		case "rolled_back":
			return { title: "Update rolled back safely", stage: status.error || "The update did not pass its health check.", detail: "The previous working CRATOR version was restored." };
		case "failed":
			return { title: "Update could not be installed", stage: status.error || "The update did not complete.", detail: "CRATOR was not changed. Close this message and try again." };
		default:
			return { title: `Updating CRATOR${version}`, stage: "Preparing update...", detail: "Keep CRATOR open. It will restart automatically." };
	}
}

export function App() {
	const [agentStatus, setAgentStatus] = useState<"unknown" | "ok" | "down">("unknown");
	const [updater, setUpdater] = useState<UpdaterStatus | null>(null);
	const [updaterBusy, setUpdaterBusy] = useState(false);
	const [showUpdateDialog, setShowUpdateDialog] = useState(false);
	const [theme, setTheme] = useState<"dark" | "light">(() => {
		const storedTheme = window.localStorage.getItem("crator-theme");
		return storedTheme === "light" ? "light" : "dark";
	});

	useEffect(() => {
		let cancelled = false;
		const check = async () => {
			let nextStatus: "ok" | "down" = "down";
			try {
				const r = await fetch("http://127.0.0.1:5757/health", { method: "GET" });
				nextStatus = r.ok ? "ok" : "down";
			} catch {
				nextStatus = "down";
			}
			if (!cancelled) {
				setAgentStatus((current) => (current === nextStatus ? current : nextStatus));
			}
		};
		check();
		const timer = window.setInterval(check, 3000);
		return () => {
			cancelled = true;
			window.clearInterval(timer);
		};
	}, []);

	useEffect(() => {
		if (agentStatus !== "ok") return;
		let cancelled = false;
		let timer: number | undefined;
		getUpdaterStatus()
			.then(async (current) => {
				if (!cancelled) {
					setUpdater(current);
					if (updateFinished(current)) setShowUpdateDialog(true);
				}
				if (current.supported !== false && !current.busy && !updateFinished(current) && !["downloading", "validating", "ready", "installing"].includes(current.state)) {
					const checked = await checkForUpdates();
					if (!cancelled) setUpdater(checked);
				}
			})
			.catch(() => void 0);
		const refreshBusyState = async () => {
			try {
				const current = await getUpdaterStatus();
				if (!cancelled) setUpdater(current);
			} catch { /* Agent may be restarting. */ }
			if (!cancelled) timer = window.setTimeout(refreshBusyState, 3000);
		};
		timer = window.setTimeout(refreshBusyState, 3000);
		return () => { cancelled = true; if (timer !== undefined) window.clearTimeout(timer); };
	}, [agentStatus]);

	useEffect(() => {
		window.localStorage.setItem("crator-theme", theme);
	}, [theme]);

	useEffect(() => {
		if (!updaterBusy || !showUpdateDialog) return;
		let cancelled = false;
		let timer: number | undefined;
		const poll = async () => {
			try {
				const current = await getUpdaterStatus();
				if (!cancelled) {
					setUpdater(current);
					if (updateFailed(current)) setUpdaterBusy(false);
				}
			} catch { /* The local agent briefly disappears during replacement. */ }
			if (!cancelled) timer = window.setTimeout(poll, 500);
		};
		timer = window.setTimeout(poll, 500);
		return () => { cancelled = true; if (timer !== undefined) window.clearTimeout(timer); };
	}, [showUpdateDialog, updaterBusy]);

	const agentIsConnected = agentStatus === "ok";
	const nextTheme = theme === "dark" ? "light" : "dark";
	const hostPlatform = updater?.platform || detectClientPlatform();
	const hostIsWindows = hostPlatform === "windows";

	const onExitCrator = async () => {
		const shouldExit = window.confirm(
			"Exit CRATOR? This will stop the local agent and any running OMR or JPG work."
		);
		if (!shouldExit) return;
		try {
			await shutdownAgent();
			setAgentStatus("down");
		} catch {
			await wait(1000);
			try {
				const r = await fetch("http://127.0.0.1:5757/health", { method: "GET" });
				if (r.ok) {
					window.alert("This CRATOR agent is older and does not support Exit CRATOR yet. Rebuild/download the latest CRATOR package to use this button.");
					setAgentStatus("ok");
					return;
				}
			} catch {
				// The agent is gone, so the close request worked even if the browser missed the response.
			}
			setAgentStatus("down");
		}
	};

	const onUpdater = async () => {
		if (updater?.supported === false) return;
		let installationStarted = false;
		setUpdaterBusy(true);
		try {
			if (!updater?.updateAvailable && updater) {
				setUpdater({ ...updater, state: "checking", error: "" });
			}
			const current = updater?.updateAvailable ? updater : await checkForUpdates();
			setUpdater(current);
			if (current.supported === false) return;
			if (!current.updateAvailable || !current.latestVersion) return;
			if (!current.packaged) {
				window.alert("Updates are available from the packaged CRATOR app, not source/development mode.");
				return;
			}
			const assistedMacUpdate = current.installMode === "assisted";
			const confirmation = assistedMacUpdate
				? `Download and verify CRATOR ${current.latestVersion} for Apple silicon? The ZIP will open after download. Quit CRATOR, extract it, and replace CRATOR.app in Applications.`
				: `Install CRATOR ${current.latestVersion}? CRATOR will verify the release, restart, and roll back automatically if its health check fails.`;
			if (!window.confirm(confirmation)) return;
			installationStarted = true;
			const startingStatus: UpdaterStatus = {
				...current,
				state: "downloading",
				bytesDownloaded: 0,
				downloadPercent: 0,
			};
			setUpdater(startingStatus);
			setShowUpdateDialog(true);
			const result = await installUpdate();
			setUpdater(result);
			if (result.installMode === "assisted" || result.requiresManualInstall) {
				return;
			}
			setAgentStatus("unknown");
			const deadline = Date.now() + 120_000;
			while (Date.now() < deadline) {
				await wait(1500);
				try {
					const response = await fetch("http://127.0.0.1:5757/health");
					const health = await response.json();
					if (response.ok && health.version === result.targetVersion) {
						setUpdater({ ...result, state: "updated", currentVersion: result.targetVersion, updateAvailable: false, downloadPercent: 100 });
						await wait(1200);
						window.location.reload();
						return;
					}
				} catch { /* Restart in progress. */ }
				try {
					const status = await getUpdaterStatus();
					if (updateFailed(status)) {
						setUpdater(status);
						return;
					}
				} catch { /* Restart in progress. */ }
			}
			setUpdater({ ...result, state: "failed", error: "CRATOR did not reconnect in time. Reopen the CRATOR app to see the final update or rollback result." });
		} catch (error: any) {
			const message = error?.message || "Could not update CRATOR.";
			if (installationStarted) {
				setUpdater((previous) => previous ? { ...previous, state: "failed", error: message } : null);
				setShowUpdateDialog(true);
			} else {
				window.alert(message);
			}
		} finally {
			setUpdaterBusy(false);
		}
	};

	const acknowledgeUpdateResult = () => {
		setShowUpdateDialog(false);
		if (!updater || !updateFinished(updater) || updaterBusy) return;
		// Terminal state is deliberately retained until the user has seen it.
		// After acknowledgement, refresh the normal header action in the
		// background without hiding a failure behind an automatic request.
		void checkForUpdates()
			.then(setUpdater)
			.catch(() => void 0);
	};

	return (
		<div className="app-shell" data-theme={theme} data-build={UI_BUILD_ID}>
			{showUpdateDialog && updater && (() => {
				const copy = updateDialogText(updater);
				const determinate = updater.state === "downloading" || updater.state === "ready" || updater.state === "downloaded" || updater.state === "updated";
				const percent = updater.state === "ready" || updater.state === "downloaded" || updater.state === "updated"
					? 100
					: Math.min(100, Math.max(0, Number(updater.downloadPercent) || 0));
				return (
					<div className="update-overlay" role="dialog" aria-modal="true" aria-labelledby="update-dialog-title" aria-describedby="update-dialog-stage">
						<div className="update-dialog">
							<h2 id="update-dialog-title">{copy.title}</h2>
							<p className="update-stage" id="update-dialog-stage" aria-live="polite">{copy.stage}</p>
							<div className={`update-progress-track${determinate ? "" : " indeterminate"}`} role="progressbar" aria-label="Update progress" aria-valuemin={0} aria-valuemax={100} aria-valuenow={determinate ? Math.round(percent) : undefined}>
								<div className="update-progress-bar" style={determinate ? { width: `${percent}%` } : undefined} />
							</div>
							<p className="update-detail">{copy.detail}</p>
							{updateFinished(updater) && (
								<div className="update-dialog-actions">
									<button className="secondary-button" type="button" onClick={acknowledgeUpdateResult}>Close</button>
								</div>
							)}
						</div>
					</div>
				);
			})()}
			<header className="app-header">
				<div className="app-header-inner">
					<div className="brand-lockup">
						<img
							src="./icon.png"
							alt="CRATOR"
							className="brand-icon"
						/>
						<div className="brand-copy">
							<h1>CRATOR</h1>
							<p>OMR processing console</p>
						</div>
					</div>
					<div className="header-actions">
						{agentIsConnected && updater && (
							<span className="version-label">Version {updater.currentVersion}</span>
						)}
						{agentIsConnected && updater && updater.supported !== false && (
							<button className="secondary-button" onClick={onUpdater} disabled={updaterBusy || updater?.busy} type="button" title={updater?.error || updater?.message}>
								{updaterBusy
									? (updater?.state === "checking" ? "Checking..." : updater?.installMode === "assisted" ? "Downloading..." : "Updating...")
									: updater?.updateAvailable
										? `${updater.installMode === "assisted" ? "Download" : "Update to"} v${updater.latestVersion}`
										: "Check for updates"}
							</button>
						)}
						{agentIsConnected && updater?.platform === "macos" && updater.supported === false && (
							<a className="secondary-button" href={MAC_ZIP_URL} download title="This older Mac build needs one manual app replacement before assisted updates are available.">
								Download latest macOS
							</a>
						)}
						<button className="theme-toggle" onClick={() => setTheme(nextTheme)} type="button">
							{nextTheme === "light" ? "Light mode" : "Dark mode"}
						</button>
						{agentIsConnected && (
							<button className="secondary-button exit-button" onClick={onExitCrator} type="button">
								Exit CRATOR
							</button>
						)}
						<span
							className={
								"agent-pill " +
								(agentIsConnected
									? "agent-pill-ok"
									: "agent-pill-down")
							}
						>
							Agent: {agentIsConnected ? "Connected" : "Not running"}
						</span>
					</div>
				</div>
			</header>
			<main className="app-main">
				{agentIsConnected ? (
					<Run />
				) : (
					<div className="panel empty-agent-panel">
						<div className="empty-agent-content">
							<span className="state-chip state-error">Agent offline</span>
							<div>
								<h2>Start CRATOR on this computer</h2>
								<p>
									Download and run the local agent, then keep this page open.
									The console reconnects automatically when the agent starts.
								</p>
							</div>
							<div className="platform-downloads">
								<div className={`platform-download-card${hostIsWindows ? " suggested" : ""}`}>
									<strong>Windows</strong>
									<a href={WINDOWS_ZIP_URL} className="primary-button" download>
										Download Windows ZIP
									</a>
									<span>Extract the ZIP, then run CRATOR.exe.</span>
								</div>
								<div className={`platform-download-card${hostPlatform === "macos" ? " suggested" : ""}`}>
									<strong>macOS</strong>
									<a href={MAC_ZIP_URL} className="primary-button" download>
										Download macOS ZIP
									</a>
									<span>Apple silicon only · macOS 26+. Extract, then open CRATOR.app.</span>
								</div>
							</div>
						</div>
					</div>
				)}
			</main>
		</div>
	);
}

