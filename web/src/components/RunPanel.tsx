/**
 * The Process screen's one panel for a run (ADR-067): every part of it in one list (reading, handwriting, JPG copies,
 * the AI check, the result files, the scans moved), each with its count, its speed and time left while it runs, what
 * it does or waits for, and how long it took; one clock for the whole run, from Start until the last part is done
 * (Google's answers included, owner's decision of 23 November 2026).
 */
import { useEffect, useRef, useState, type ReactNode } from "react";
import { ArrowRight, ChartBar, CheckCircle, FileXls, FolderOpen, ListChecks, Stop, TerminalWindow, Warning, WarningCircle } from "@phosphor-icons/react";
import { getRecentLogs, openOutput, type CompressStatus, type Status } from "../api/agent";
import { errorMessage } from "../api/http";
import { getAiBatch, openRunPath, aiBatchActive, type AiBatch } from "../api/platform";
import { getScanMoves, openMovedScans, type ScanMoves } from "../api/scanMoves";
import { navigate } from "../lib/router";
import { formatNumber, useApp, usePolling } from "../lib/store";
import { addSample, clockWords, onlyGoogleLeft, partRate, runActive, runClock, runParts, runTitle, timeLeftWords, tookWords, type Part, type Sample } from "../lib/runParts";
import { plural } from "../lib/handwriting";
import { Button, Notice, Panel, ProgressBar, Stat } from "../ui";

export type RunExpect = { copies: boolean; moves: boolean; ai: boolean; reading: boolean };

const MOVE_STATES = new Set(["waiting", "moving", "unread"]);

export function RunPanel({
	status, compress, sessionId, clickedAt, expect, onStopHandwriting, onStopCopies,
}: {
	status: Status | null;
	compress: CompressStatus | null;
	sessionId: string | null;
	clickedAt: number | null;
	expect: RunExpect;
	onStopHandwriting: () => void;
	onStopCopies: () => void;
}) {
	const { toast } = useApp();
	const runDir = status?.runDir ?? null;
	const done = status?.state === "done";
	const [moves, setMoves] = useState<ScanMoves | null>(null);
	const [ai, setAi] = useState<AiBatch | null>(null);
	const [movesMisses, setMovesMisses] = useState(0);
	const [now, setNow] = useState(() => Date.now() / 1000);
	useEffect(() => {
		setMoves(null);
		setAi(null);
		setMovesMisses(0);
	}, [runDir]);

	// The scans move and the Google batch begin once the run is done: asked for until they end (a move that never
	// comes, an older agent, is given up after about 15 s; a batch the run did not start is never asked for).
	const movesExpected = expect.moves && done && !status?.finishError;
	const movesLive = Boolean(moves && (MOVE_STATES.has(moves.state) || moves.running));
	usePolling(
		async () => {
			if (!runDir) return;
			try {
				const answer = await getScanMoves(runDir);
				setMoves(answer.moves);
				if (!answer.moves) setMovesMisses((count) => count + 1);
			} catch {
				setMovesMisses((count) => count + 1);
			}
		},
		1000,
		Boolean(runDir && movesExpected && (movesLive || (!moves && movesMisses < 15))),
	);
	const aiStarted = Boolean(status?.aiBatch?.started);
	usePolling(
		async () => {
			if (!runDir) return;
			try {
				setAi((await getAiBatch(runDir)).batch);
			} catch {
				/* the batch's state not read just now: asked again */
			}
		},
		2000,
		Boolean(runDir && done && aiStarted && (!ai || (aiBatchActive(ai) && ai.state !== "error"))),
	);

	const parts = runParts({
		status, compress, ai,
		moves: movesExpected && (moves || movesMisses < 15) ? moves : null,
		expect: { ...expect, moves: expect.moves && (!done || moves !== null || movesMisses < 15) },
		clickedAt,
	});
	const active = runActive(parts, status);
	useEffect(() => {
		if (!active) return;
		const timer = window.setInterval(() => setNow(Date.now() / 1000), 1000);
		return () => window.clearInterval(timer);
	}, [active]);

	// Each running part's samples (seconds, count): its speed over the last half minute.
	const samples = useRef<Record<string, Sample[]>>({});
	const counted = useRef<Record<string, number>>({});
	for (const part of parts) {
		if (part.done === null || part.state !== "run") continue;
		if (counted.current[part.key] === part.done && samples.current[part.key]?.length) continue;
		counted.current[part.key] = part.done;
		samples.current[part.key] = addSample(samples.current[part.key] ?? [], Date.now() / 1000, part.done);
	}

	const clock = runClock(parts, status, clickedAt, now);
	const title = runTitle(parts, status);
	const subtitle = [status?.runDir ? baseName(status.runDir) : null, status?.progress?.total ? plural(status.progress.total, "sheet") : null, status?.templateName]
		.filter(Boolean)
		.join(" · ");
	const finished = !active && title === "Done";
	const counts = status?.counts;
	const flagged = counts ? counts.review + counts.error : 0;

	const actionFor = (part: Part): ReactNode => {
		if (part.key === "handwriting" && part.state === "run" && status?.contactState === "running")
			return <Button size="sm" variant="ghost" onClick={onStopHandwriting}>Stop handwriting only</Button>;
		if (part.key === "copies" && part.state === "run" && compress?.state !== "stopping" && compress?.stage !== "waiting" && compress?.stage !== "turning" && (!status || status.state !== "stopping"))
			return <Button size="sm" variant="ghost" onClick={onStopCopies}>Stop JPG copies</Button>;
		if (part.key === "copies" && part.state === "done" && (compress?.progress?.total ?? 0) > 0 && sessionId)
			return (
				<Button size="sm" variant="ghost" icon={<FolderOpen size={14} />} onClick={() => void openOutput(sessionId, compress?.outputPath ?? null).catch((error) => toast("error", "Could not open the folder", errorMessage(error)))}>
					Open
				</Button>
			);
		if (part.key === "moves" && part.state === "done" && runDir && moves) {
			const open = (which: "processed" | "errors") => void openMovedScans(runDir, which).catch((error) => toast("error", "Could not open the folder", errorMessage(error)));
			return (
				<>
					{(moves.moved?.processed ?? 0) > 0 && <Button size="sm" variant="ghost" icon={<FolderOpen size={14} />} onClick={() => open("processed")}>Processed_files</Button>}
					{(moves.moved?.errors ?? 0) > 0 && <Button size="sm" variant="ghost" icon={<FolderOpen size={14} />} onClick={() => open("errors")}>Error_files</Button>}
				</>
			);
		}
		return null;
	};

	return (
		<Panel
			className="run-panel"
			title={
				<h2 className="row">
					{finished && <CheckCircle size={20} weight="fill" color="var(--success)" aria-hidden />}
					{(status?.state === "stopped" || status?.state === "error") && <Warning size={20} weight="fill" color={status.state === "stopped" ? "var(--text-3)" : "var(--danger)"} aria-hidden />}
					{title}
				</h2>
			}
			subtitle={subtitle || undefined}
			actions={
				<div className="run-clock" role="timer" aria-live="off" aria-label={active ? "Time since Start" : "Time in all"}>
					<span className="num">{clockWords(clock.seconds !== null && !active ? Math.round(clock.seconds) : clock.seconds)}</span>
					<span className="label">{active ? "elapsed" : "in all"}</span>
				</div>
			}
		>
			<div className="col gap-3">
				{finished && counts && (
					<div className="grid-3">
						<Stat value={formatNumber(counts.ok)} label="OK" tone="ok" />
						<Stat value={formatNumber(counts.review)} label="Need review" tone={counts.review ? "review" : undefined} />
						<Stat value={formatNumber(counts.error)} label="Errors" tone={counts.error ? "error" : undefined} />
					</div>
				)}
				{onlyGoogleLeft(parts, status) && (
					<p className="run-banner">The reading is done. You can start the next batch; this one finishes by itself, and Results shows it.</p>
				)}
				<ol className="run-parts">
					{parts.map((part) => (
						<PartRow key={part.key} part={part} samples={samples.current[part.key] ?? []} now={now} action={actionFor(part)} />
					))}
				</ol>
				{done && !counts && <p className="small muted">The sheet counts could not be read here; open the results to see them.</p>}
				{done && status?.workers && (
					<p className="xsmall muted">
						{status.workers.threads !== undefined && status.workers.threads !== status.workers.processes * status.workers.threadsPerProcess
							? `Read with ${status.workers.threads} workers in ${status.workers.processes} processes.`
							: `Read with ${status.workers.processes} × ${status.workers.threadsPerProcess} workers.`}
					</p>
				)}
				{status?.warnings?.map((warning) => (
					<Notice key={warning} tone="warning">
						{warning}
					</Notice>
				))}
				{status?.state === "error" && status.error && <Notice tone="error">{status.error}</Notice>}
				{status?.state === "stopped" && <p className="small muted">Processing was stopped. Start again to process the folder from the beginning.</p>}
				{(status?.state === "error" || status?.state === "stopped") && sessionId && <RecentLogs sessionId={sessionId} />}
				{done && runDir && (
					<div className="col gap-2">
						<Button variant={flagged ? "primary" : "default"} icon={<ListChecks size={15} />} onClick={() => navigate("results", { dir: runDir, filter: flagged ? "attention" : "" })} block>
							{flagged ? `Review ${formatNumber(flagged)} flagged sheet${flagged === 1 ? "" : "s"}` : "Browse results"}
							<ArrowRight size={14} />
						</Button>
						<Button icon={<ChartBar size={15} />} onClick={() => navigate("evaluate", { dir: runDir })} block>
							Grade with an answer key
						</Button>
						<div className="row">
							<Button size="sm" variant="ghost" icon={<FolderOpen size={14} />} onClick={() => void openRunPath(runDir, "folder").catch((error) => toast("error", "Could not open the folder", errorMessage(error)))}>
								Open folder
							</Button>
							{status?.outputs?.some((item) => item.type === "xlsx") && (
								<Button size="sm" variant="ghost" icon={<FileXls size={14} />} onClick={() => void openRunPath(runDir, "xlsx").catch((error) => toast("error", "Could not open the file", errorMessage(error)))}>
									Open Excel
								</Button>
							)}
						</div>
					</div>
				)}
			</div>
		</Panel>
	);
}

function PartRow({ part, samples, now, action }: { part: Part; samples: Sample[]; now: number; action: ReactNode }) {
	const running = part.state === "run";
	const rate = running && part.timed ? partRate(samples, part, now) : null;
	const left = rate && part.total !== null && part.done !== null ? timeLeftWords(((part.total - part.done) / rate) * 60) : null;
	const took = part.started !== null && part.ended !== null ? tookWords(part.ended - part.started) : null;
	const workEnd = part.workEnded ?? part.ended;
	const average = part.state === "done" && took && part.done && part.started !== null && workEnd !== null && workEnd - part.started >= 2 && part.unit !== "scans"
		? `${formatNumber(Math.round((part.done / (workEnd - part.started)) * 60))} a minute`
		: null;
	const count = part.done === null ? "" : part.total ? `${formatNumber(part.done)} / ${formatNumber(part.total)}` : formatNumber(part.done);
	return (
		<li className={`run-part ${part.state}`}>
			<span className="run-part-icon" aria-hidden>
				{part.state === "done" ? <CheckCircle size={18} weight="fill" /> : part.state === "error" ? <WarningCircle size={18} weight="fill" /> : part.state === "stopped" ? <Stop size={14} weight="fill" /> : null}
			</span>
			<div className="col run-part-body">
				<div className="run-part-head">
					<span className="run-part-name">{part.name}</span>
					<span className="run-part-count">{count}</span>
				</div>
				{running && part.total !== null && part.done !== null && <ProgressBar value={part.done} max={Math.max(1, part.total)} thin label={`${part.name} progress`} />}
				{running && part.done === null && part.words?.startsWith("Packing") && <ProgressBar value={0} max={1} indeterminate thin label={`${part.name} progress`} />}
				{(rate !== null || left) && (
					<div className="run-part-meta">
						<span>{rate !== null ? <><b>{formatNumber(Math.round(rate))}</b> {part.unit} a minute</> : ""}</span>
						<span>{left ?? ""}</span>
					</div>
				)}
				{running && part.timed && rate === null && <div className="run-part-meta"><span>Working out the speed…</span><span /></div>}
				{part.state === "done" && (took || part.note || average) && (
					<div className="run-part-meta">
						<span>{took ? `Done in ${took}` : "Done"}</span>
						<span>{part.note ?? average ?? ""}</span>
					</div>
				)}
				{part.words && <div className={`run-part-words ${part.state}`}>{part.words}</div>}
				{part.problem && <div className="run-part-problem">{part.problem}</div>}
				{action && <div className="run-part-actions">{action}</div>}
			</div>
		</li>
	);
}

function baseName(path: string): string {
	const parts = path.split(/[\\/]+/).filter(Boolean);
	return parts[parts.length - 1] ?? "";
}

// One bounded snapshot on request (ADR-010): never streamed, refreshed only when asked.
function RecentLogs({ sessionId }: { sessionId: string }) {
	const [lines, setLines] = useState<string[] | null>(null);
	const [loading, setLoading] = useState(false);
	const [error, setError] = useState<string | null>(null);
	const load = async () => {
		setLoading(true);
		setError(null);
		try {
			setLines((await getRecentLogs(sessionId, 20)).lines);
		} catch (err) {
			setError(errorMessage(err));
		} finally {
			setLoading(false);
		}
	};
	return (
		<div className="col gap-2">
			<div className="row">
				<Button size="sm" variant="ghost" icon={<TerminalWindow size={14} />} onClick={load} disabled={loading}>
					{lines ? "Refresh recent logs" : "Show recent logs"}
				</Button>
			</div>
			{error && <Notice tone="error">{error}</Notice>}
			{lines && (lines.length ? <pre className="log-snapshot">{lines.join("\n")}</pre> : <p className="small muted">No log lines were written.</p>)}
		</div>
	);
}
