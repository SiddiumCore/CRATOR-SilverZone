import { useEffect, useMemo, useRef, useState } from "react";
import {
	ArrowRight,
	ChartBar,
	CheckCircle,
	ClockCounterClockwise,
	FileXls,
	Flask,
	FolderOpen,
	ListChecks,
	Play,
	Stop,
	ArrowsLeftRight,
	TerminalWindow,
	Warning,
} from "@phosphor-icons/react";
import { createSession, getActiveSessions, getGeminiSettings, getRecentLogs, getStatus, getSystemPaths, startRun, stopContactRun, stopRun, type GeminiSettings, type Status, type SystemCapabilities } from "../api/agent";
import { errorMessage } from "../api/http";
import { listRuns, listTemplates, openRunPath, peekRun, pickFolder, type RunEntry, type TemplateSummary } from "../api/platform";
import { FALLBACK_WORKERS, PROCESSING_DEFAULTS, sameValue, useRestoreDefaults } from "../components/defaults";
import { GuideLink } from "../guide/GuideLink";
import { TemplateCard, TemplateLightbox, TemplatePickerDialog, templateFacts } from "../components/TemplateGallery";
import { TestDialog } from "../components/TestDialog";
import { navigate, type Route } from "../lib/router";
import { formatDate, formatDuration, formatNumber, useApp, usePolling } from "../lib/store";
import { BubbleCheck, Button, DefaultsButton, EmptyState, Field, Notice, NumberStepper, Panel, PathPicker, ProgressBar, Stat, Switch, useConfirm } from "../ui";

const ACTIVE = new Set(["running", "queued", "finalizing", "stopping"]);

function baseName(path: string | null): string {
	if (!path) return "";
	const parts = path.split(/[\\/]+/).filter(Boolean);
	return parts[parts.length - 1] ?? "";
}

function joinPath(base: string, ...parts: string[]): string {
	const separator = base.includes("\\") ? "\\" : "/";
	return [base.replace(/[\\/]+$/, ""), ...parts].join(separator);
}

export function ProcessPage({ route: _route }: { route: Route }) {
	const { prefs, setPrefs, toast, platform, setReviewCount } = useApp();
	const confirm = useConfirm();
	const [templates, setTemplates] = useState<TemplateSummary[]>([]);
	const [templatesLoaded, setTemplatesLoaded] = useState(false);
	const [capabilities, setCapabilities] = useState<SystemCapabilities | null>(null);
	const [gemini, setGemini] = useState<GeminiSettings | null>(null);
	const [pickerOpen, setPickerOpen] = useState(false);
	const [zoomIndex, setZoomIndex] = useState<number | null>(null);
	const [testOpen, setTestOpen] = useState(false);
	const [sessionId, setSessionId] = useState<string | null>(null);
	const [status, setStatus] = useState<Status | null>(null);
	const [starting, setStarting] = useState(false);
	const [startError, setStartError] = useState<string | null>(null);
	const [recent, setRecent] = useState<RunEntry[]>([]);
	const samples = useRef<Array<{ t: number; n: number }>>([]);
	const startedAt = useRef<number | null>(null);

	const template = templates.find((item) => item.id === prefs.templateId) ?? null;
	const hasHandwriting = Boolean(template?.zones?.handwriting);
	const readHandwriting = hasHandwriting && prefs.readHandwriting;
	// Older summaries have no engine split: every handwriting zone was Gemini.
	const geminiZones = template?.handwritingEngines?.gemini ?? template?.zones?.handwriting ?? 0;
	const offlineZones = template?.handwritingEngines?.local ?? 0;
	const needsGeminiKey = readHandwriting && geminiZones > 0;
	const running = Boolean(status && ACTIVE.has(status.state));

	useEffect(() => {
		listTemplates()
			.then((response) => {
				setTemplates(response.templates);
				setTemplatesLoaded(true);
				if (!response.templates.some((item) => item.id === prefs.templateId) && response.templates.length) {
					setPrefs({ templateId: response.templates[0].id });
				}
			})
			.catch((error) => toast("error", "Templates could not be loaded", errorMessage(error)));
		getGeminiSettings().then(setGemini).catch(() => setGemini(null));
		listRuns()
			.then((response) => setRecent(response.runs.slice(0, 5)))
			.catch(() => void 0);
		getActiveSessions()
			.then((response) => {
				const active = response.sessions.find((item) => ACTIVE.has(item.state) || ACTIVE.has(item.omrState ?? ""));
				if (active) {
					setSessionId(active.sessionId);
					// Elapsed time keeps counting from the real start after leaving and coming back.
					if (active.startedAt) startedAt.current = active.startedAt * 1000;
					setStatus({ state: "running" });
				}
			})
			.catch(() => void 0);
	}, []); // eslint-disable-line react-hooks/exhaustive-deps

	useEffect(() => {
		if (status?.state !== "done" && status?.state !== "error" && status?.state !== "stopped") return;
		listRuns()
			.then((response) => setRecent(response.runs.slice(0, 5)))
			.catch(() => void 0);
	}, [status?.state]);

	useEffect(() => {
		getSystemPaths(needsGeminiKey, false, readHandwriting && offlineZones > 0)
			.then(setCapabilities)
			.catch(() => void 0);
	}, [needsGeminiKey, readHandwriting, offlineZones]);

	const defaultOutput = useMemo(() => {
		if (!capabilities || !prefs.inputDir) return null;
		return joinPath(capabilities.downloadsPath, "CRATOR Results", baseName(prefs.inputDir) || "Run");
	}, [capabilities, prefs.inputDir]);
	const outputDir = prefs.outputDir || defaultOutput;
	const maxWorkers = capabilities?.max_omr_threads ?? 8;
	const workers = Math.min(maxWorkers, prefs.workers ?? capabilities?.recommended_omr_threads ?? FALLBACK_WORKERS);

	// "Use defaults" for the Output panel: result files, handwriting and workers
	// (null = the count the agent recommends for this computer and template).
	const restoreDefaults = useRestoreDefaults();
	const defaultWorkers = Math.min(maxWorkers, capabilities?.recommended_omr_threads ?? FALLBACK_WORKERS);
	const outputIsDefault =
		sameValue(prefs.formats, PROCESSING_DEFAULTS.formats) && workers === defaultWorkers && (!hasHandwriting || prefs.readHandwriting === PROCESSING_DEFAULTS.readHandwriting);
	const restoreOutputDefaults = () => {
		const previous = { formats: prefs.formats, readHandwriting: prefs.readHandwriting, workers: prefs.workers };
		restoreDefaults(
			() => setPrefs({ formats: [...PROCESSING_DEFAULTS.formats], readHandwriting: PROCESSING_DEFAULTS.readHandwriting, workers: PROCESSING_DEFAULTS.workers }),
			() => setPrefs(previous),
		);
	};

	usePolling(
		async () => {
			if (!sessionId) return;
			try {
				const next = await getStatus(sessionId);
				setStatus(next);
				const processed = next.progress?.processed ?? 0;
				const now = Date.now();
				samples.current.push({ t: now, n: processed });
				samples.current = samples.current.filter((sample) => now - sample.t < 6000);
				if (next.state === "done" && next.counts) setReviewCount(next.counts.review + next.counts.error);
			} catch {
				/* transient while the agent is busy */
			}
		},
		700,
		running,
	);

	const rate = useMemo(() => {
		const list = samples.current;
		if (list.length < 2) return null;
		const first = list[0];
		const last = list[list.length - 1];
		const seconds = (last.t - first.t) / 1000;
		if (seconds <= 0.5 || last.n <= first.n) return null;
		return ((last.n - first.n) / seconds) * 60;
	}, [status]);

	const chooseFolder = async (kind: "input" | "output") => {
		try {
			const picked = await pickFolder(kind === "input" ? "Choose the folder with scanned sheets" : "Choose where results are saved");
			if (kind === "input") setPrefs({ inputDir: picked.path });
			else setPrefs({ outputDir: picked.path });
		} catch (error) {
			const message = errorMessage(error);
			if (!message.includes("No folder")) toast("error", "Folder picker failed", message);
		}
	};

	const toggleFormat = (format: string, on: boolean) => {
		const next = new Set(prefs.formats);
		if (on) next.add(format);
		else next.delete(format);
		next.add("csv");
		setPrefs({ formats: ["csv", "xlsx", "accdb"].filter((item) => next.has(item)) });
	};

	const start = async () => {
		if (!template || !prefs.inputDir || !outputDir) return;
		setStartError(null);
		if (needsGeminiKey && gemini && !gemini.configured) {
			setStartError(
				platform === "macos"
					? "This template reads handwriting with Gemini, which needs a Gemini API key. Add it in Settings, or turn handwriting off."
					: "This template reads handwriting with Gemini, which needs a Gemini API key in gemini_config.json (Settings shows where). Add it there, or turn handwriting off.",
			);
			return;
		}
		// Warn before replacing results that a reviewer has corrected or graded.
		try {
			const existing = await peekRun(outputDir);
			if (existing.exists && (existing.corrected || existing.verified || existing.graded)) {
				const parts = [
					existing.corrected ? `${existing.corrected} corrected sheet${existing.corrected === 1 ? "" : "s"}` : "",
					existing.verified ? `${existing.verified} verified` : "",
					existing.graded ? "grading settings" : "",
				].filter(Boolean);
				const ok = await confirm({
					title: "Replace the results in this folder?",
					body: `This output folder already has results with ${parts.join(", ")}. Processing again replaces them; the previous results are kept as a backup (.crator.prev) until the next run. To keep both, choose another output folder.`,
					confirmLabel: "Process and replace",
					danger: true,
				});
				if (!ok) return;
			}
		} catch {
			/* the check is advisory */
		}
		setStarting(true);
		try {
			const id = sessionId ?? (await createSession());
			setSessionId(id);
			samples.current = [];
			startedAt.current = Date.now();
			await startRun(id, {
				templateId: template.id,
				inputDirPath: prefs.inputDir,
				outputDirPath: outputDir,
				numThreads: workers,
				outputFormats: prefs.formats,
				extractContactInfo: readHandwriting,
				infoThreads: prefs.infoThreads,
			});
			setStatus({ state: "running", progress: { processed: 0, total: 0, remaining: 0, percent: 0 } });
		} catch (error) {
			setStartError(errorMessage(error, "Processing could not start."));
		} finally {
			setStarting(false);
		}
	};

	const stop = async () => {
		if (!sessionId) return;
		try {
			setStatus(await stopRun(sessionId));
		} catch (error) {
			toast("error", "Could not stop", errorMessage(error));
		}
	};

	const stopHandwriting = async () => {
		if (!sessionId) return;
		try {
			setStatus(await stopContactRun(sessionId));
		} catch (error) {
			toast("error", "Could not stop handwriting reading", errorMessage(error));
		}
	};

	const canStart = Boolean(template && prefs.inputDir && outputDir && !running && !template.problem);

	return (
		<div className="page">
			<div className="page-inner">
				<div className="page-head">
					<div>
						<div className="page-title">
							<h1>Process sheets</h1>
							<GuideLink id="process" title="Process sheets" size="md" />
						</div>
						<p className="lede">Choose a template and a folder of scanned sheets. CRATOR reads every bubble, barcode and handwriting zone, then writes CSV and Excel results you can review and grade.</p>
					</div>
				</div>
				<div className="split">
					<div className="col gap-4">
						<Panel
							title="Template"
							subtitle="Where everything sits on the sheet"
							actions={
								<>
									<Button size="sm" icon={<Flask size={14} />} onClick={() => setTestOpen(true)} disabled={!template || Boolean(template?.problem) || running} title={running ? "Wait for the current run to finish" : undefined}>
										Test on samples
									</Button>
									<Button size="sm" icon={<ArrowsLeftRight size={14} />} onClick={() => setPickerOpen(true)} disabled={running} title={running ? "Wait for the current run to finish" : undefined}>
										Change
									</Button>
								</>
							}
						>
							{template ? (
								<div className="current-template">
									<TemplateCard template={template} onZoom={() => setZoomIndex(Math.max(0, templates.findIndex((item) => item.id === template.id)))} />
									<div className="col gap-3">
										<div>
											<h2>{template.name}</h2>
											<p className="small muted">{templateFacts(template)}</p>
										</div>
										{template.description && <p className="small secondary-text text-pretty">{template.description}</p>}
										<p className="xsmall muted">Tip: test on 5 sheets after changing a template. It takes a second and shows exactly what a full run will read.</p>
									</div>
								</div>
							) : templatesLoaded ? (
								<EmptyState title="No template yet" actions={<Button variant="primary" onClick={() => navigate("templates")}>Create a template</Button>}>
									Create one in Templates: Draw on a scanned template, or Design a new template.
								</EmptyState>
							) : (
								<div className="skeleton" style={{ height: 140 }} />
							)}
						</Panel>

						<Panel title="Sheets" subtitle="Scans can be JPG, PNG, TIFF, BMP or WEBP; sub-folders are included">
							<div className="col gap-4">
								<Field label="Scanned sheets folder">
									<PathPicker value={prefs.inputDir} placeholder="Choose the folder with scanned sheets" onPick={() => chooseFolder("input")} disabled={running} />
								</Field>
								<Field label="Save results to" help={!prefs.outputDir && defaultOutput ? "Default: a folder named after the input, inside Downloads > CRATOR Results." : "Results in this folder are replaced when you run again."}>
									<PathPicker
										value={prefs.outputDir}
										placeholder={defaultOutput ? defaultOutput : "Choose an input folder first"}
										onPick={() => chooseFolder("output")}
										onClear={prefs.outputDir ? () => setPrefs({ outputDir: null }) : undefined}
										disabled={running}
									/>
								</Field>
							</div>
						</Panel>

						<Panel title="Output" actions={<DefaultsButton onClick={restoreOutputDefaults} isDefault={outputIsDefault} disabled={running} disabledReason="Settings are locked while sheets are being processed" what="the output settings" />}>
							<div className="col gap-4">
								<div className="row wrap gap-6">
									<BubbleCheck square checked label="CSV" onChange={() => void 0} disabled />
									<BubbleCheck square checked={prefs.formats.includes("xlsx")} label="Excel (.xlsx)" onChange={(on) => toggleFormat("xlsx", on)} disabled={running} />
									<BubbleCheck square checked={prefs.formats.includes("accdb")} label="Access (.accdb)" onChange={(on) => toggleFormat("accdb", on)} disabled={running} />
								</div>
								{hasHandwriting && (
									<div className="col gap-2">
										<Switch
											checked={prefs.readHandwriting}
											onChange={(value) => setPrefs({ readHandwriting: value })}
											label={geminiZones > 0 ? (offlineZones > 0 ? "Read handwriting (Gemini and offline)" : "Read handwriting with Gemini") : "Read handwriting offline"}
											description={
												geminiZones > 0 && !gemini?.configured
													? platform === "macos"
														? "Needs a Gemini API key. Add one in Settings."
														: "Needs a Gemini API key in gemini_config.json."
													: [
															geminiZones > 0 ? "Gemini runs alongside bubble reading in its own process and uses your API key." : "",
															offlineZones > 0
																? `Offline zones are read on this computer by ${capabilities?.offline_handwriting_reserve || "a few"} reader processes beside the bubble workers, so slightly fewer workers are recommended.`
																: "",
														]
															.filter(Boolean)
															.join(" ")
											}
											disabled={running}
										/>
									</div>
								)}
								<div className="row wrap gap-4">
									<Field label="Workers" help={`Up to ${maxWorkers} on this computer. More workers = faster, as long as the computer stays responsive.`}>
										<NumberStepper value={workers} onChange={(value) => setPrefs({ workers: value })} min={1} max={maxWorkers} ariaLabel="Workers" />
									</Field>
								</div>
							</div>
						</Panel>

						{startError && <Notice tone="error">{startError}</Notice>}
						<div className="start-bar">
							<div className="col" style={{ gap: 2 }}>
								<strong>{template ? template.name : "No template selected"}</strong>
								<span className="small muted truncate">{prefs.inputDir ? `${baseName(prefs.inputDir)} → ${baseName(outputDir)}` : "Choose the scanned sheets folder to begin"}</span>
							</div>
							{running ? (
								<Button size="lg" variant="danger" icon={<Stop size={16} weight="fill" />} onClick={stop} disabled={status?.state === "stopping"}>
									Stop
								</Button>
							) : (
								<Button size="lg" variant="primary" icon={<Play size={16} weight="fill" />} onClick={start} loading={starting} disabled={!canStart}>
									Start processing
								</Button>
							)}
						</div>
					</div>

					<div className="col gap-4 sticky-col">
						<RunPanel status={status} running={running} rate={rate} startedAt={startedAt.current} sessionId={sessionId} onStopHandwriting={stopHandwriting} />
						{!running && (
							<Panel title="Recent results" actions={<Button size="sm" variant="ghost" onClick={() => navigate("results")}>All results</Button>}>
								{recent.length ? (
									<div className="recent-list">
										{recent.map((run) => (
											<button key={run.dir} type="button" className="recent-item" onClick={() => navigate("results", { dir: run.dir })}>
												<ClockCounterClockwise size={16} className="muted" />
												<div className="col grow" style={{ gap: 0 }}>
													<span className="truncate">{run.name}</span>
													<span className="xsmall muted">
														{run.counts?.total ?? 0} sheets · {formatDate(run.created)}
													</span>
												</div>
												{run.counts?.review || run.counts?.error ? <span className="badge review">{(run.counts.review ?? 0) + (run.counts.error ?? 0)}</span> : <span className="badge ok">OK</span>}
											</button>
										))}
									</div>
								) : (
									<p className="small muted">Finished runs appear here for quick review.</p>
								)}
							</Panel>
						)}
					</div>
				</div>
			</div>
			<TemplatePickerDialog open={pickerOpen} onClose={() => setPickerOpen(false)} templates={templates} selectedId={prefs.templateId} onSelect={(id) => setPrefs({ templateId: id })} />
			{zoomIndex !== null && templates.length > 0 && (
				<TemplateLightbox
					templates={templates}
					index={Math.min(zoomIndex, templates.length - 1)}
					onIndexChange={setZoomIndex}
					onClose={() => setZoomIndex(null)}
					selectedId={prefs.templateId}
					useDisabledReason={running ? "Wait for the current run to finish." : null}
					onUse={(chosen) => {
						setZoomIndex(null);
						if (chosen.problem) return;
						if (chosen.id !== prefs.templateId) {
							setPrefs({ templateId: chosen.id });
							toast("success", "Template selected for processing", chosen.name);
						}
					}}
				/>
			)}
			{testOpen && template && (
				<TestDialog
					open={testOpen}
					onClose={() => setTestOpen(false)}
					templateId={template.id}
					onProceed={
						prefs.inputDir
							? () => {
									setTestOpen(false);
									void start();
								}
							: undefined
					}
					onTemplateChanged={(saved) => {
						setTemplates((current) => [...current.filter((item) => item.id !== saved.id), saved]);
						setPrefs({ templateId: saved.id });
					}}
				/>
			)}
		</div>
	);
}

function RunPanel({ status, running, rate, startedAt, sessionId, onStopHandwriting }: { status: Status | null; running: boolean; rate: number | null; startedAt: number | null; sessionId: string | null; onStopHandwriting: () => void }) {
	const [now, setNow] = useState(Date.now());
	useEffect(() => {
		if (!running) return;
		const timer = window.setInterval(() => setNow(Date.now()), 1000);
		return () => window.clearInterval(timer);
	}, [running]);

	if (!status || status.state === "idle") {
		return (
			<Panel title="Ready" subtitle="Nothing is running">
				<ul className="steps-hint">
					<li>Pick the template that matches your answer sheet.</li>
					<li>Test it on a few sheets to confirm every mark is read.</li>
					<li>Process the whole folder, then review flagged sheets.</li>
				</ul>
			</Panel>
		);
	}

	const progress = status.progress;
	const processed = progress?.processed ?? 0;
	const total = progress?.total ?? 0;
	const remaining = Math.max(0, total - processed);
	const eta = rate && rate > 0 ? (remaining / rate) * 60 : null;
	const elapsed = startedAt ? (now - startedAt) / 1000 : null;
	const contact = status.contactProgress;

	if (running) {
		const finishing = status.state === "finalizing" || (total > 0 && processed >= total);
		return (
			<Panel title={status.state === "stopping" ? "Stopping" : finishing ? "Writing results" : "Processing"} subtitle={status.templateName}>
				<div className="col gap-4">
					<div className="run-figure">
						<span className="num">{formatNumber(processed)}</span>
						<span className="muted">of {formatNumber(total)} sheets</span>
					</div>
					<ProgressBar value={processed} max={Math.max(1, total)} indeterminate={!total} label="OMR progress" />
					<div className="grid-3">
						<Stat value={rate ? formatNumber(rate) : "-"} label="Sheets / min" tone="accent" />
						<Stat value={finishing ? "-" : formatDuration(eta)} label="Time left" />
						<Stat value={formatDuration(elapsed)} label="Elapsed" />
					</div>
					{progress?.message && <p className="small muted">{progress.message}</p>}
					{status.mode === "combined" && contact && (
						<div className="col gap-2 handwriting-progress">
							<div className="row between">
								<span className="small">Handwriting</span>
								<span className="small num muted">
									{formatNumber(contact.processed)} / {formatNumber(contact.total || total)}
									{contact.failed ? ` · ${contact.failed} failed` : ""}
								</span>
							</div>
							<ProgressBar value={contact.processed} max={Math.max(1, contact.total || total)} thin label="Handwriting progress" />
							{/* Nothing left to stop once every sheet's handwriting is read (the results are still being written). */}
							{status.contactState === "running" && !(contact.total > 0 && contact.processed >= contact.total) && (
								<Button size="sm" variant="ghost" onClick={onStopHandwriting}>
									Stop handwriting only
								</Button>
							)}
						</div>
					)}
				</div>
			</Panel>
		);
	}

	const counts = status.counts;
	const runDir = status.runDir;
	if (status.state === "done" && counts) {
		const flagged = counts.review + counts.error;
		return (
			<Panel title={<span className="row"><CheckCircle size={20} weight="fill" color="var(--success)" /> Finished</span>} subtitle={status.templateName}>
				<div className="col gap-4">
					<div className="grid-3">
						<Stat value={formatNumber(counts.ok)} label="OK" tone="ok" />
						<Stat value={formatNumber(counts.review)} label="Need review" tone={counts.review ? "review" : undefined} />
						<Stat value={formatNumber(counts.error)} label="Errors" tone={counts.error ? "error" : undefined} />
					</div>
					<p className="small muted">
						{formatNumber(counts.total)} sheets in {formatDuration(status.seconds)} at about {formatNumber(status.rate ?? 0)} sheets per minute
						{status.workers ? (
							<span style={{ whiteSpace: "nowrap" }}>
								{" "}
								({status.workers.processes} × {status.workers.threadsPerProcess} workers)
							</span>
						) : (
							""
						)}
						.
					</p>
					{status.warnings?.map((warning) => (
						<Notice key={warning} tone="warning">
							{warning}
						</Notice>
					))}
					<div className="col gap-2">
						{runDir && (
							<Button variant={flagged ? "primary" : "default"} icon={<ListChecks size={15} />} onClick={() => navigate("results", { dir: runDir, filter: flagged ? "attention" : "" })} block>
								{flagged ? `Review ${formatNumber(flagged)} flagged sheet${flagged === 1 ? "" : "s"}` : "Browse results"}
								<ArrowRight size={14} />
							</Button>
						)}
						{runDir && (
							<Button icon={<ChartBar size={15} />} onClick={() => navigate("evaluate", { dir: runDir })} block>
								Grade with an answer key
							</Button>
						)}
						<div className="row">
							{runDir && (
								<Button size="sm" variant="ghost" icon={<FolderOpen size={14} />} onClick={() => openRunPath(runDir, "folder")}>
									Open folder
								</Button>
							)}
							{runDir && status.outputs?.some((item) => item.type === "xlsx") && (
								<Button size="sm" variant="ghost" icon={<FileXls size={14} />} onClick={() => openRunPath(runDir, "xlsx")}>
									Open Excel
								</Button>
							)}
						</div>
					</div>
				</div>
			</Panel>
		);
	}

	return (
		<Panel title={<span className="row"><Warning size={20} weight="fill" color={status.state === "stopped" ? "var(--text-3)" : "var(--danger)"} /> {status.state === "stopped" ? "Stopped" : "Stopped with an error"}</span>}>
			<div className="col gap-3">
				{status.error && <Notice tone="error">{status.error}</Notice>}
				{status.state === "error" && !status.error && <p className="small muted">Processing ended unexpectedly. The recent log lines below usually say why.</p>}
				{status.state === "stopped" && <p className="small muted">Processing was stopped. Start again to process the folder from the beginning.</p>}
				{sessionId && <RecentLogs sessionId={sessionId} />}
			</div>
		</Panel>
	);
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
