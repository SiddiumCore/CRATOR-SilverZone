import { useEffect, useState } from "react";
import { CheckCircle, FileImage, FolderOpen, MagnifyingGlass, Stop, Warning } from "@phosphor-icons/react";
import { createSession, getActiveSessions, getCompressionStatus, getSystemPaths, openOutput, runFileMatch, startCompression, stopCompression, type CompressStatus, type FileMatchResult } from "../api/agent";
import { errorMessage } from "../api/http";
import { pickFolder } from "../api/platform";
import { useRestoreDefaults } from "../components/defaults";
import { GuideLink } from "../guide/GuideLink";
import { formatNumber, useApp, usePolling } from "../lib/store";
import { sayFolderWindowOpen } from "../lib/folderWindow";
import { Button, DefaultsButton, Field, Notice, Panel, PathPicker, ProgressBar, Segmented, Stat } from "../ui";

let toolsSession: string | null = null;
async function session(): Promise<string> {
	if (!toolsSession) toolsSession = await createSession();
	return toolsSession;
}

export function ToolsPage() {
	const [tool, setTool] = useState<"compress" | "match">("compress");
	// SilverZone (owner, 11 November 2026): JPG compression is on the Process screen ("Compress scans to JPG");
	// it stays here only for an older agent, which has no such choice there.
	const [olderAgent, setOlderAgent] = useState(false);
	useEffect(() => {
		getSystemPaths()
			.then((paths) => setOlderAgent(!paths.features?.includes("processCompress")))
			.catch(() => void 0);
	}, []);
	const current = olderAgent ? tool : "match";
	return (
		<div className="page">
			<div className="page-inner">
				<div className="page-head">
					<div>
						<div className="page-title">
							<h1>Tools</h1>
							<GuideLink id="tools" title="Tools" size="md" />
						</div>
						<p className="lede">
							{olderAgent
								? "Helpers for preparing scans: shrink large TIFF/JPEG scans into compact JPGs, and check that folder and file names line up before processing."
								: "Check that folder and file names line up before processing. JPG copies of the scans are made on the Process screen (Compress scans to JPG)."}
						</p>
					</div>
					{olderAgent && (
						<Segmented
							value={tool}
							onChange={setTool}
							ariaLabel="Tool"
							options={[
								{ value: "compress", label: "JPG compression", icon: <FileImage size={15} /> },
								{ value: "match", label: "File name check", icon: <MagnifyingGlass size={15} /> },
							]}
						/>
					)}
				</div>
				{current === "compress" ? <CompressTool /> : <FileMatchTool />}
			</div>
		</div>
	);
}

function CompressTool() {
	const { toast } = useApp();
	const [input, setInput] = useState<string | null>(null);
	const [output, setOutput] = useState<string | null>(null);
	const [status, setStatus] = useState<CompressStatus | null>(null);
	const [error, setError] = useState<string | null>(null);
	const active = status ? ["queued", "running", "stopping"].includes(status.state) : false;

	usePolling(
		async () => {
			if (!toolsSession) return;
			try {
				setStatus(await getCompressionStatus(toolsSession, false));
			} catch {
				/* one missed check: the next one follows in a moment (inspection W2) */
			}
		},
		800,
		active,
	);

	// Re-attach to a compression that is still running (after switching tabs,
	// screens, or reloading the page).
	useEffect(() => {
		let cancelled = false;
		(async () => {
			try {
				if (!toolsSession) {
					const { sessions } = await getActiveSessions();
					const running = sessions.find((item) => item.compressState && ["queued", "running", "stopping"].includes(item.compressState));
					if (running) toolsSession = running.sessionId;
				}
				if (!toolsSession) return;
				const current = await getCompressionStatus(toolsSession, false);
				if (cancelled || current.state === "idle") return;
				setStatus(current);
				if (current.inputPath) setInput(current.inputPath);
				if (current.outputPath) setOutput(current.outputPath);
			} catch {
				/* nothing to restore */
			}
		})();
		return () => {
			cancelled = true;
		};
	}, []);

	const choose = async (kind: "input" | "output") => {
		try {
			const picked = await pickFolder(kind === "input" ? "Choose scans to compress" : "Choose where JPGs are saved");
			if (kind === "input") setInput(picked.path);
			else setOutput(picked.path);
		} catch (pickError) {
			if (sayFolderWindowOpen(pickError, toast)) return;
			const message = errorMessage(pickError);
			if (!message.includes("No folder")) toast("error", "Folder picker failed", message);
		}
	};

	const start = async () => {
		if (!input) return;
		setError(null);
		try {
			const id = await session();
			setStatus(await startCompression(id, { inputDirPath: input, outputDirPath: output ?? undefined, outputDirName: output ? undefined : "CRATOR-Compressed-JPG" }));
		} catch (startError) {
			setError(errorMessage(startError));
		}
	};

	// "Use defaults": the JPGs go to Downloads > CRATOR-Compressed-JPG (the agent's
	// default_compress_output_dir) when no folder is chosen. The scans folder has no default.
	const restoreDefaults = useRestoreDefaults();
	const restoreCompressionDefaults = () => {
		const previous = output;
		restoreDefaults(
			() => setOutput(null),
			() => setOutput(previous),
		);
	};

	const progress = status?.progress;
	return (
		<div className="split">
			<Panel
				title="Compress scans to JPG"
				subtitle="Keeps the folder structure; output names never collide"
				actions={<DefaultsButton onClick={restoreCompressionDefaults} isDefault={output === null} disabled={active} disabledReason="Settings are locked while compression runs" what="the compression settings" />}
			>
				<div className="col gap-4">
					<Field label="Scans folder">
						<PathPicker value={input} placeholder="Choose a folder of TIFF/JPEG scans" onPick={() => choose("input")} disabled={active} />
					</Field>
					<Field label="Save JPGs to" help="Default: Downloads > CRATOR-Compressed-JPG">
						<PathPicker value={output} placeholder="Downloads > CRATOR-Compressed-JPG" onPick={() => choose("output")} onClear={output ? () => setOutput(null) : undefined} disabled={active} />
					</Field>
					{error && <Notice tone="error">{error}</Notice>}
					<div className="row end">
						{active ? (
							<Button variant="danger" icon={<Stop size={15} weight="fill" />} onClick={() => toolsSession && void stopCompression(toolsSession).then(setStatus).catch((error) => toast("error", "Could not stop the compression", errorMessage(error)))}>
								Stop
							</Button>
						) : (
							<Button variant="primary" onClick={start} disabled={!input}>
								Start compression
							</Button>
						)}
					</div>
				</div>
			</Panel>
			<Panel title="Progress">
				{status && status.state !== "idle" ? (
					<div className="col gap-4">
						<ProgressBar value={progress?.processed ?? 0} max={Math.max(1, progress?.total ?? 0)} indeterminate={!progress?.total && active} label="Compression progress" tone={status.state === "done" ? "success" : undefined} />
						<div className="grid-2">
							<Stat value={formatNumber(progress?.processed ?? 0)} label="Done" />
							<Stat value={formatNumber(progress?.total ?? 0)} label="Total" />
						</div>
						{status.state === "done" && (progress?.total ?? 0) === 0 && <Notice tone="warning">No TIFF or JPEG images were found in that folder, so nothing was compressed.</Notice>}
						{status.state === "done" && (progress?.total ?? 0) > 0 && (
							<Notice tone="success" action={<Button size="sm" icon={<FolderOpen size={14} />} onClick={() => toolsSession && void openOutput(toolsSession, status.outputPath ?? null).catch((error) => toast("error", "Could not open the folder", errorMessage(error)))}>Open</Button>}>
								Compression finished.
							</Notice>
						)}
						{status.state === "stopped" && (
							<Notice tone="info">
								Compression stopped. {formatNumber(progress?.processed ?? 0)} of {formatNumber(progress?.total ?? 0)} images were compressed; the originals are untouched.
							</Notice>
						)}
						{status.errors?.length ? <Notice tone="error">{status.errors[status.errors.length - 1]}</Notice> : null}
					</div>
				) : (
					<p className="small muted">Progress appears here once compression starts.</p>
				)}
			</Panel>
		</div>
	);
}

function FileMatchTool() {
	const { toast } = useApp();
	const [input, setInput] = useState<string | null>(null);
	const [result, setResult] = useState<FileMatchResult | null>(null);
	const [error, setError] = useState<string | null>(null);
	const [running, setRunning] = useState(false);
	useEffect(() => setResult(null), [input]);

	const choose = async () => {
		try {
			setInput((await pickFolder("Choose a folder to check")).path);
		} catch (pickError) {
			if (sayFolderWindowOpen(pickError, toast)) return;
			const message = errorMessage(pickError);
			if (!message.includes("No folder")) toast("error", "Folder picker failed", message);
		}
	};

	const run = async () => {
		if (!input) return;
		setRunning(true);
		setError(null);
		try {
			setResult(await runFileMatch(await session(), input));
		} catch (runError) {
			setError(errorMessage(runError));
		} finally {
			setRunning(false);
		}
	};

	return (
		<div className="split">
			<Panel title="File name check" subtitle="Each sub-folder's file names should start with the first 7 characters of the folder name">
				<div className="col gap-4">
					<Field label="Folder to check">
						<PathPicker value={input} placeholder="Choose a batch folder" onPick={choose} />
					</Field>
					{error && <Notice tone="error">{error}</Notice>}
					<div className="row end">
						<Button variant="primary" onClick={run} loading={running} disabled={!input}>
							Run check
						</Button>
					</div>
				</div>
			</Panel>
			<Panel title="Report">
				{result ? (
					<div className="col gap-4">
						<Notice tone={result.ok ? "success" : "warning"} title={result.ok ? "Everything looks right" : "Needs attention"}>
							{result.ok || !result.folderCount ? result.remark : matchProblems(result)}
						</Notice>
						<div className="grid-2">
							<Stat value={formatNumber(result.folderCount)} label="Folders" />
							<Stat value={formatNumber(result.fileCount)} label="Files" />
							<Stat value={formatNumber(result.totalJpg)} label="JPG/JPEG" />
							<Stat value={formatNumber(result.totalTif)} label="TIF/TIFF" />
						</div>
						<ReportList title="Name mismatches" empty="No file name mismatches." items={result.mismatches.map((item) => [item.folder, `${formatNumber(item.mismatchCount)} ${item.mismatchCount === 1 ? "file does" : "files do"} not start with “${item.expectedPrefix}”`])} />
						<ReportList title="Nested folders" empty="No unexpected nested folders." items={result.nestedFolders.map((item) => [item.folder, item.nestedFolders.join(", ")])} />
						{result.permissionErrors.length > 0 && <ReportList title="Folders CRATOR could not read" empty="" items={result.permissionErrors.map((path) => ["Permission needed", path])} />}
						<ReportList title="Folders with TIF files" empty="No TIF/TIFF files." items={result.foldersWithTif.slice(0, 30).map((item) => [item.folder, `${item.tifCount} TIF, ${item.jpgCount} JPG`])} />
					</div>
				) : (
					<p className="small muted">Run the check to see a folder report.</p>
				)}
			</Panel>
		</div>
	);
}

/** What the check found, in one sentence (the agent's remark only says "Needs attention."). */
function matchProblems(result: FileMatchResult): string {
	const count = (n: number, one: string, many: string) => `${formatNumber(n)} ${n === 1 ? one : many}`;
	const parts = [
		result.mismatches.length ? `${count(result.mismatches.length, "folder has", "folders have")} files whose names do not start with the first 7 characters of the folder name` : "",
		result.nestedFolders.length ? `${count(result.nestedFolders.length, "folder has", "folders have")} folders inside it` : "",
		result.permissionErrors.length ? `${count(result.permissionErrors.length, "folder", "folders")} could not be read` : "",
	].filter(Boolean);
	return parts.length ? `${parts.join("; ")}.` : result.remark;
}

function ReportList({ title, empty, items }: { title: string; empty: string; items: Array<[string, string]> }) {
	return (
		<div className="col gap-2">
			<h3>{title}</h3>
			{items.length ? (
				<div className="report-list">
					{items.map(([name, detail]) => (
						<div key={name + detail} className="report-row">
							<Warning size={14} className="report-icon" />
							<strong className="truncate">{name}</strong>
							<span className="small muted break-anywhere">{detail}</span>
						</div>
					))}
				</div>
			) : (
				<p className="small row" style={{ color: "var(--success)" }}>
					<CheckCircle size={14} weight="fill" /> {empty}
				</p>
			)}
		</div>
	);
}
