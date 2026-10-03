import { useEffect, useState } from "react";
import { ArrowsClockwise, DownloadSimple } from "@phosphor-icons/react";
import { checkForUpdates, getUpdaterStatus, installUpdate, type UpdaterStatus } from "../api/agent";
import { BASE } from "../api/http";
import { Button, Dialog, ProgressBar } from "../ui";
import { useApp } from "../lib/store";

const MAC_ZIP_URL = "https://github.com/SiddiumCore/OMR/releases/latest/download/CRATOR-macOS-arm64.zip";
const wait = (ms: number) => new Promise((resolve) => window.setTimeout(resolve, ms));
const updateFailed = (status: UpdaterStatus) => status.state === "failed" || status.state === "rolled_back";
const updateFinished = (status: UpdaterStatus) => status.state === "downloaded" || status.state === "updated" || updateFailed(status);

function formatBytes(value?: number) {
	const bytes = Math.max(0, Number(value) || 0);
	if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} KB`;
	return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function dialogCopy(status: UpdaterStatus) {
	const version = status.latestVersion ? ` v${status.latestVersion}` : "";
	switch (status.state) {
		case "downloading": {
			const percent = Math.min(100, Math.max(0, Number(status.downloadPercent) || 0));
			return { title: `Updating CRATOR${version}`, stage: `Downloading update - ${percent.toFixed(1)}%`, detail: `${formatBytes(status.bytesDownloaded)} of ${formatBytes(status.assetSize)}. Keep CRATOR open.` };
		}
		case "validating":
			return { title: `Updating CRATOR${version}`, stage: "Verifying the downloaded update", detail: "Checking the SHA-256 digest, contents and version before installation." };
		case "ready":
			return { title: `Updating CRATOR${version}`, stage: "Download verified. Preparing installation", detail: "CRATOR will close and restart automatically." };
		case "downloaded":
			return {
				title: `CRATOR${version} is ready to install`,
				stage: status.archiveOpened ? "The verified macOS ZIP was saved in Downloads and opened." : "The verified macOS ZIP was saved in Downloads.",
				detail: status.message || "Quit CRATOR, extract the ZIP, and replace CRATOR.app in Applications.",
			};
		case "installing":
			return { title: `Updating CRATOR${version}`, stage: "Installing update and restarting CRATOR", detail: "Keep this window open. Your templates, settings, inputs and outputs are preserved." };
		case "updated":
			return { title: "Update complete", stage: `CRATOR${version} is ready.`, detail: "Reconnecting to the updated console." };
		case "rolled_back":
			return { title: "Update rolled back safely", stage: status.error || "The update did not pass its health check.", detail: "The previous working CRATOR version was restored." };
		case "failed":
			return { title: "Update could not be installed", stage: status.error || "The update did not complete.", detail: "CRATOR was not changed. Close this message and try again." };
		default:
			return { title: `Updating CRATOR${version}`, stage: "Preparing update", detail: "Keep CRATOR open. It will restart automatically." };
	}
}

export function UpdaterControl({ onConnectionLost }: { onConnectionLost: () => void }) {
	const { toast } = useApp();
	const [updater, setUpdater] = useState<UpdaterStatus | null>(null);
	const [busy, setBusy] = useState(false);
	const [showDialog, setShowDialog] = useState(false);

	useEffect(() => {
		let cancelled = false;
		let timer: number | undefined;
		getUpdaterStatus()
			.then(async (current) => {
				if (cancelled) return;
				setUpdater(current);
				// Only surface a persisted terminal state from a real (supported) updater.
				if (current.supported !== false && updateFinished(current)) setShowDialog(true);
				if (current.supported !== false && !current.busy && !updateFinished(current) && !["downloading", "validating", "ready", "installing"].includes(current.state)) {
					const checked = await checkForUpdates();
					if (!cancelled) setUpdater(checked);
				}
			})
			.catch(() => void 0);
		const refresh = async () => {
			try {
				const current = await getUpdaterStatus();
				if (!cancelled) setUpdater(current);
			} catch {
				/* agent may be restarting */
			}
			if (!cancelled) timer = window.setTimeout(refresh, 15000);
		};
		timer = window.setTimeout(refresh, 15000);
		return () => {
			cancelled = true;
			if (timer !== undefined) window.clearTimeout(timer);
		};
	}, []);

	useEffect(() => {
		if (!busy || !showDialog) return;
		let cancelled = false;
		let timer: number | undefined;
		const poll = async () => {
			try {
				const current = await getUpdaterStatus();
				if (!cancelled) {
					setUpdater(current);
					if (updateFailed(current)) setBusy(false);
				}
			} catch {
				/* the agent briefly disappears during replacement */
			}
			if (!cancelled) timer = window.setTimeout(poll, 500);
		};
		timer = window.setTimeout(poll, 500);
		return () => {
			cancelled = true;
			if (timer !== undefined) window.clearTimeout(timer);
		};
	}, [busy, showDialog]);

	const run = async () => {
		if (!updater || updater.supported === false) return;
		let started = false;
		setBusy(true);
		try {
			const current = updater.updateAvailable ? updater : await checkForUpdates();
			setUpdater(current);
			if (!current.updateAvailable || !current.latestVersion) {
				toast("info", "CRATOR is up to date", `Version ${current.currentVersion}`);
				return;
			}
			if (!current.packaged) {
				toast("info", "Updates install from the packaged app", "Source/development mode does not self-update.");
				return;
			}
			const assisted = current.installMode === "assisted";
			const ok = window.confirm(
				assisted
					? `Download and verify CRATOR ${current.latestVersion} for Apple silicon? The ZIP will open after download. Quit CRATOR, extract it, and replace CRATOR.app in Applications.`
					: `Install CRATOR ${current.latestVersion}? CRATOR will verify the release, restart, and roll back automatically if its health check fails.`,
			);
			if (!ok) return;
			started = true;
			setUpdater({ ...current, state: "downloading", bytesDownloaded: 0, downloadPercent: 0 });
			setShowDialog(true);
			const result = await installUpdate();
			setUpdater(result);
			if (result.installMode === "assisted" || result.requiresManualInstall) return;
			onConnectionLost();
			const deadline = Date.now() + 120_000;
			while (Date.now() < deadline) {
				await wait(1500);
				try {
					const response = await fetch(`${BASE}/health`);
					const health = await response.json();
					if (response.ok && health.version === result.targetVersion) {
						setUpdater({ ...result, state: "updated", currentVersion: result.targetVersion, updateAvailable: false, downloadPercent: 100 });
						await wait(1200);
						window.location.reload();
						return;
					}
				} catch {
					/* restart in progress */
				}
				try {
					const status = await getUpdaterStatus();
					if (updateFailed(status)) {
						setUpdater(status);
						return;
					}
				} catch {
					/* restart in progress */
				}
			}
			setUpdater({ ...result, state: "failed", error: "CRATOR did not reconnect in time. Reopen CRATOR to see the final update or rollback result." });
		} catch (error: any) {
			const message = error?.message || "Could not update CRATOR.";
			if (started) {
				setUpdater((previous) => (previous ? { ...previous, state: "failed", error: message } : null));
				setShowDialog(true);
			} else toast("error", "Update check failed", message);
		} finally {
			setBusy(false);
		}
	};

	const acknowledge = () => {
		setShowDialog(false);
		if (!updater || !updateFinished(updater) || busy) return;
		void checkForUpdates().then(setUpdater).catch(() => void 0);
	};

	if (!updater) return null;
	const copy = dialogCopy(updater);
	const determinate = ["downloading", "ready", "downloaded", "updated"].includes(updater.state);
	const percent = ["ready", "downloaded", "updated"].includes(updater.state) ? 100 : Math.min(100, Math.max(0, Number(updater.downloadPercent) || 0));

	return (
		<>
			<div className="col" style={{ gap: 6 }}>
				<span className="xsmall muted hide-collapsed">Version {updater.currentVersion}</span>
				{updater.supported !== false ? (
					<Button size="sm" variant={updater.updateAvailable ? "primary" : "subtle"} icon={updater.updateAvailable ? <DownloadSimple size={14} /> : <ArrowsClockwise size={14} />} onClick={run} loading={busy} disabled={updater.busy} className="hide-collapsed">
						{updater.updateAvailable ? `${updater.installMode === "assisted" ? "Download" : "Update to"} v${updater.latestVersion}` : "Check for updates"}
					</Button>
				) : updater.platform === "macos" ? (
					<a className="btn sm subtle hide-collapsed" href={MAC_ZIP_URL} download>
						Download latest macOS
					</a>
				) : null}
			</div>
			<Dialog open={showDialog} onClose={acknowledge} title={copy.title} dismissable={updateFinished(updater)} footer={updateFinished(updater) ? <Button onClick={acknowledge}>Close</Button> : undefined}>
				<div className="col gap-3">
					<p className="secondary-text" aria-live="polite">
						{copy.stage}
					</p>
					<ProgressBar value={percent} indeterminate={!determinate} label="Update progress" />
					<p className="small muted">{copy.detail}</p>
				</div>
			</Dialog>
		</>
	);
}
