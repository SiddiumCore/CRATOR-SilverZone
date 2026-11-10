import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { CaretLeft, ChartBar, CheckCircle, FolderSimplePlus, Key, ListNumbers, Medal, WarningCircle } from "@phosphor-icons/react";
import { evalContext, evalResult, evalRunningJob, runEvaluation, saveEvalConfig, validateEval, type EvalConfig, type EvalContext, type EvalResult } from "../api/evaluate";
import { errorMessage, isLicenceBlocked } from "../api/http";
import { cancelJob, listRuns, openRun, waitForJob, type Job, type RunEntry } from "../api/platform";
import { GradingTab } from "../evaluate/GradingTab";
import { KeyTab } from "../evaluate/KeyTab";
import { MarkingTab } from "../evaluate/MarkingTab";
import { ResultsTab, type OutputFolder, type OutputOptions, type StudentFilter, type StudentsView, type StudentsViewLink } from "../evaluate/ResultsTab";
import { DEFAULT_OUTPUTS } from "../evaluate/defaults";
import { KeepEndName } from "../components/KeepEndName";
import { GuideLink } from "../guide/GuideLink";
import { answeredCount, maxMarks, num, setNames, settledCount } from "../evaluate/model";
import { navigate, type Route } from "../lib/router";
import { sayFolderWindowOpen } from "../lib/folderWindow";
import { formatDate, formatNumber, useApp } from "../lib/store";
import { useLeaveGuard } from "../lib/leaveGuard";
import { Button, EmptyState, IconButton, Notice, Panel } from "../ui";

type TabKey = "key" | "marking" | "grading" | "results";
/** The guide section for each tab (the "?" in the top bar). */
const GUIDE_SECTION: Record<TabKey, string> = { key: "evaluate-key", marking: "evaluate-marking", grading: "evaluate-grading", results: "evaluate-results" };
const GUIDE_TITLE: Record<TabKey, string> = { key: "Answer key", marking: "Marking", grading: "Grades and ranking", results: "Results: grade and read the dashboard" };
const TABS: TabKey[] = ["key", "marking", "grading", "results"];
const OUTPUTS_KEY = "crator-eval-outputs";

function readOutputs(): OutputOptions {
	try {
		const raw = window.localStorage.getItem(OUTPUTS_KEY);
		return raw ? { ...DEFAULT_OUTPUTS, ...JSON.parse(raw) } : DEFAULT_OUTPUTS;
	} catch {
		return DEFAULT_OUTPUTS;
	}
}

/**
 * The view the Evaluate URL asks for: the tab, and on Results the Students list
 * (`student` = the open student's index, `sq` search, `sf` filter, `sp` page
 * offset). Read once when the screen opens; later changes are written back in
 * place (see writeUrl) and never reload the screen.
 */
type StartView = { tab: TabKey | null; students: StudentsView | null };

function readStartView(query: URLSearchParams): StartView {
	const tab = query.get("tab") as TabKey | null;
	const index = Number(query.get("student") ?? "");
	const student = query.get("student") !== null && Number.isInteger(index) && index >= 0 ? index : null;
	const filter = (["pass", "fail", "flagged"] as const).find((value) => value === query.get("sf")) ?? "";
	const offset = Math.max(0, Math.floor(Number(query.get("sp")) || 0));
	const q = query.get("sq") ?? "";
	const students = student !== null || q || filter || offset ? { student, q, filter: filter as StudentFilter, offset } : null;
	const startTab = tab && TABS.includes(tab) ? tab : students ? "results" : null;
	return { tab: startTab, students: startTab === "results" ? students : null };
}

export function EvaluatePage({ route }: { route: Route }) {
	const dir = route.query.get("dir");
	if (!dir) return <EvaluatePicker />;
	return <EvaluateWorkspace key={dir} dir={dir} query={route.query} />;
}

// ------------------------------------------------------------------ picker

function EvaluatePicker() {
	const { toast } = useApp();
	const [runs, setRuns] = useState<RunEntry[] | null>(null);
	const [opening, setOpening] = useState(false);
	useEffect(() => {
		listRuns()
			.then((response) => setRuns(response.runs))
			.catch((error) => {
				setRuns([]);
				toast("error", "Results could not be listed", errorMessage(error));
			});
	}, [toast]);
	const pick = async () => {
		setOpening(true);
		try {
			const response = await openRun({ pick: true });
			navigate("evaluate", { dir: response.dir });
		} catch (error) {
			if (sayFolderWindowOpen(error, toast)) return;
			const message = errorMessage(error);
			if (!message.includes("No folder")) toast("error", "Could not open results", message);
		} finally {
			setOpening(false);
		}
	};
	return (
		<div className="page">
			<div className="page-inner">
				<div className="page-head">
					<div>
						<div className="page-title">
							<h1>Evaluate</h1>
							<GuideLink id="evaluate" title="Evaluate" size="md" />
						</div>
						<p className="lede">Grade a processed batch: enter or import the answer key, set marking (negative and partial marking, sections), grades and ranking, then export ranked Excel results and an analysis report.</p>
					</div>
					<Button icon={<FolderSimplePlus size={15} />} onClick={pick} loading={opening}>
						Open results folder
					</Button>
				</div>
				{runs === null ? (
					<div className="skeleton" style={{ height: 120 }} />
				) : runs.length ? (
					<div className="eval-run-grid">
						{runs.map((run) => (
							<button key={run.dir} type="button" className="eval-run-card" onClick={() => navigate("evaluate", { dir: run.dir })}>
								<span className="eval-run-icon">
									<ChartBar size={18} />
								</span>
								<span className="col" style={{ gap: 2, minWidth: 0 }}>
									<strong className="truncate-host">
										<KeepEndName name={run.name} />
									</strong>
									<span className="small muted truncate">{run.template}</span>
									<span className="xsmall muted">
										{formatNumber(run.counts?.total)} sheets · {formatDate(run.created)}
									</span>
								</span>
							</button>
						))}
					</div>
				) : (
					<Panel>
						<EmptyState icon={<ChartBar size={28} />} title="Nothing to grade yet" actions={<Button variant="primary" onClick={() => navigate("process")}>Process sheets</Button>}>
							Process a folder of answer sheets first. Its results appear here for grading.
						</EmptyState>
					</Panel>
				)}
			</div>
		</div>
	);
}

// --------------------------------------------------------------- workspace

function EvaluateWorkspace({ dir, query }: { dir: string; query: URLSearchParams }) {
	const { toast } = useApp();
	// Read once: URL changes made while the screen is open must not reload it.
	const [start] = useState(() => readStartView(query));
	const [context, setContext] = useState<EvalContext | null>(null);
	const [loadError, setLoadError] = useState<string | null>(null);
	const [config, setConfig] = useState<EvalConfig | null>(null);
	const configRef = useRef(config);
	configRef.current = config;
	const [savedJson, setSavedJson] = useState("");
	const [tab, setTab] = useState<TabKey>(start.tab ?? "key");
	const [activeSet, setActiveSet] = useState("A");
	const [validation, setValidation] = useState<{ ok: boolean; error?: string; warnings: string[] } | null>(null);
	const [saving, setSaving] = useState(false);
	const [job, setJob] = useState<Job | null>(null);
	const [result, setResult] = useState<EvalResult | null>(null);
	const [resultLoading, setResultLoading] = useState(false);
	const [outputs, setOutputsState] = useState<OutputOptions>(readOutputs);
	// Where grading saves its files, per batch (null = the results folder); the
	// last grading's choice comes back with the context.
	const [outputDir, setOutputDir] = useState<string | null>(null);
	const [everSaved, setEverSaved] = useState(false);
	// Dirty = changed since loaded or saved. A run opened with default settings
	// is not "unsaved" until the user changes something.
	const dirty = Boolean(config) && JSON.stringify(config) !== savedJson;
	const dirtyRef = useRef(dirty);
	dirtyRef.current = dirty;
	const [, setUrlTick] = useState(0);

	/**
	 * Update the Evaluate URL in place (no history entry, no route change, no
	 * reload) so a reload, Back from Results or a "Back to" link returns to this
	 * view. With unsaved changes the screen re-renders once, so the leave guard
	 * takes the new URL as "here".
	 */
	const writeUrl = useCallback((patch: Record<string, string | number | null>) => {
		const [path, search = ""] = window.location.hash.split("?");
		if (path !== "#/evaluate") return; // already leaving this screen
		const params = new URLSearchParams(search);
		for (const [key, value] of Object.entries(patch)) {
			if (value === null || value === "") params.delete(key);
			else params.set(key, String(value));
		}
		const next = `${path}?${params.toString()}`;
		if (next === window.location.hash) return;
		window.history.replaceState(window.history.state, "", next);
		if (dirtyRef.current) setUrlTick((tick) => tick + 1);
	}, []);

	// The Students list to restore once (from the URL), and how it writes back.
	const restoreRef = useRef(start.students);
	const studentsView = useMemo<StudentsViewLink>(
		() => ({
			initial: () => restoreRef.current,
			restored: () => {
				restoreRef.current = null;
			},
			write: (patch) => {
				const out: Record<string, string | number | null> = {};
				if ("student" in patch) out.student = patch.student ?? null;
				if ("q" in patch) out.sq = patch.q ?? null;
				if ("filter" in patch) out.sf = patch.filter ?? null;
				if ("offset" in patch) out.sp = patch.offset || null;
				writeUrl(out);
			},
		}),
		[writeUrl],
	);
	// The tab lives in the URL too; leaving Results closes the student and resets the list.
	useEffect(() => {
		writeUrl(tab === "results" ? { tab } : { tab, student: null, sq: null, sf: null, sp: null });
	}, [tab, writeUrl]);
	const folder = useMemo<OutputFolder>(() => ({ value: outputDir, set: setOutputDir, resultsDir: dir }), [dir, outputDir]);

	const setOutputs = (next: OutputOptions) => {
		setOutputsState(next);
		try {
			window.localStorage.setItem(OUTPUTS_KEY, JSON.stringify(next));
		} catch {
			/* storage unavailable */
		}
	};

	const loadResult = useCallback(async () => {
		setResultLoading(true);
		try {
			setResult(await evalResult(dir));
		} catch {
			setResult(null);
		} finally {
			setResultLoading(false);
		}
	}, [dir]);

	useEffect(() => {
		let cancelled = false;
		evalContext(dir)
			.then((next) => {
				if (cancelled) return;
				setContext(next);
				setConfig(next.config);
				setSavedJson(JSON.stringify(next.config));
				setEverSaved(next.saved);
				setActiveSet(setNames(next.config)[0]);
				setOutputDir(next.last?.outputDir ?? null);
				if (next.last) {
					void loadResult();
					if (!start.tab) setTab(answeredCount(next.config, setNames(next.config)[0]) ? "results" : "key");
				}
			})
			.catch((error) => !cancelled && setLoadError(errorMessage(error)));
		// Re-attach to a grading job that is still running (e.g. after leaving the page).
		evalRunningJob(dir)
			.then((response) => {
				if (!cancelled && response.job) {
					setTab("results");
					void follow(response.job);
				}
			})
			.catch(() => undefined);
		return () => {
			cancelled = true;
		};
	}, [dir, loadResult]); // eslint-disable-line react-hooks/exhaustive-deps

	// Server-side validation of the whole config, debounced.
	useEffect(() => {
		if (!config || !context) return;
		const timer = window.setTimeout(() => {
			validateEval(dir, config)
				.then((response) => setValidation({ ok: response.ok, error: response.error, warnings: response.warnings ?? [] }))
				.catch(() => undefined);
		}, 450);
		return () => window.clearTimeout(timer);
	}, [config, context, dir]);

	const { leave: leaveTo } = useLeaveGuard(dirty, "Leave without saving?", "Your answer key and marking changes are not saved yet.");

	const update = useCallback((fn: (current: EvalConfig) => EvalConfig) => setConfig((current) => (current ? fn(current) : current)), []);
	const bodyRef = useRef<HTMLDivElement>(null);
	useEffect(() => {
		bodyRef.current?.scrollTo({ top: 0 });
	}, [tab]);
	// "Change" beside "Top of each sheet" (Results): Grades & ranking, scrolled to Student
	// details once the tab is on screen (a ref: resetting it must not re-run this effect).
	const showDetails = useRef(false);
	useEffect(() => {
		if (!showDetails.current || tab !== "grading") return;
		showDetails.current = false;
		const frame = window.requestAnimationFrame(() => {
			const anchor = document.getElementById("student-details");
			if (!anchor) return;
			anchor.scrollIntoView({ block: "start", behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
			anchor.focus({ preventScroll: true });
			anchor.classList.remove("flash");
			void anchor.offsetWidth; // restart the outline animation
			anchor.classList.add("flash");
		});
		return () => window.cancelAnimationFrame(frame);
	}, [tab]);

	const keyed = useMemo(() => (config ? setNames(config).reduce((sum, name) => sum + answeredCount(config, name), 0) : 0), [config]);
	const gradeBlocker = !config ? "Loading" : keyed === 0 ? "Enter or import the answer key first." : validation && !validation.ok ? validation.error ?? "The settings have a problem." : null;

	const save = async (quiet = false) => {
		if (!config) return null;
		const sent = config;
		setSaving(true);
		try {
			const response = await saveEvalConfig(dir, sent);
			// A change typed while the save was on its way stays (and shows as not saved yet); only an
			// unchanged config takes the agent's tidied copy (inspection W6).
			if (configRef.current === sent) setConfig(response.config);
			setSavedJson(JSON.stringify(response.config));
			setEverSaved(true);
			if (!quiet) toast("success", "Evaluation settings saved");
			return response.config;
		} catch (error) {
			toast("error", "Settings could not be saved", errorMessage(error));
			return null;
		} finally {
			setSaving(false);
		}
	};

	/** Follow a grading job until it ends, then refresh the dashboard. */
	const follow = async (started: Job) => {
		setJob(started);
		let lost = false;
		try {
			const finished = await waitForJob(started.id, setJob, 400);
			setJob(finished);
			if (finished.state === "done") {
				await loadResult();
				const res = finished.result as { warnings?: string[] } | null;
				toast("success", "Grading finished", res?.warnings?.length ? `${res.warnings.length} ${res.warnings.length === 1 ? "note" : "notes"} to read on the dashboard` : "Results, ranks and the report are ready.");
			} else if (finished.state === "error") {
				toast("error", "Grading failed", finished.error ?? undefined);
			} else if (finished.state === "cancelled") {
				toast("info", "Grading cancelled");
			}
		} catch (error) {
			lost = true;
			toast("error", "Lost track of the grading job", errorMessage(error));
		} finally {
			// A job that could not be followed no longer keeps Grade disabled (inspection W3).
			setJob((current) => (current?.state === "running" && !lost ? current : null));
		}
	};

	const grade = async () => {
		if (!config || gradeBlocker) return;
		const formats = [outputs.xlsx ? "xlsx" : "", outputs.csv ? "csv" : ""].filter(Boolean);
		setTab("results");
		let started: Job;
		try {
			started = await runEvaluation(dir, config, { formats, report: outputs.report, studentReports: outputs.studentReports, checkedSheets: outputs.checkedSheets, outputDir });
		} catch (error) {
			if (!isLicenceBlocked(error)) toast("error", "Grading could not start", errorMessage(error));
			return;
		}
		// Grading saves the settings first.
		setSavedJson(JSON.stringify(config));
		setEverSaved(true);
		await follow(started);
	};

	const cancelGrading = async () => {
		if (!job) return;
		try {
			await cancelJob(job.id);
		} catch (error) {
			toast("error", "Could not cancel", errorMessage(error));
		}
	};

	const leave = () => leaveTo("evaluate");

	if (loadError) {
		return (
			<div className="page">
				<div className="page-inner narrow">
					<Notice tone="error" title="These results cannot be graded">
						{loadError}
					</Notice>
					<div>
						<Button onClick={() => navigate("evaluate")}>Back</Button>
					</div>
				</div>
			</div>
		);
	}
	if (!context || !config) {
		return (
			<div className="page">
				<div className="page-inner">
					<div className="skeleton" style={{ height: 56 }} />
					<div className="skeleton" style={{ height: 420 }} />
				</div>
			</div>
		);
	}

	const names = setNames(config);
	const keyCount = settledCount(config, activeSet);
	const tabs: Array<{ key: TabKey; label: string; icon: JSX.Element; note: string }> = [
		{ key: "key", label: "Answer key", icon: <Key size={16} />, note: names.length > 1 ? `${names.length} sets` : `${keyCount}/${config.questions.length}` },
		{ key: "marking", label: "Marking", icon: <ListNumbers size={16} />, note: `max ${num(maxMarks(config), 2)}` },
		{ key: "grading", label: "Grades & ranking", icon: <Medal size={16} />, note: config.grading.bands.length ? `${config.grading.bands.length} ${config.grading.bands.length === 1 ? "grade" : "grades"}` : "" },
		{ key: "results", label: "Results", icon: <ChartBar size={16} />, note: result ? "graded" : "" },
	];

	return (
		<div className="page full eval-page">
			<div className="topbar">
				<div className="topbar-title">
					<IconButton label="All batches" onClick={leave}>
						<CaretLeft size={16} />
					</IconButton>
					<h1 className="topbar-name">
						<KeepEndName name={context.name} />
					</h1>
					<span className="crumb">
						{context.templateName} · {formatNumber(context.sheets ?? 0)} sheets
					</span>
					<GuideLink id={GUIDE_SECTION[tab]} title={GUIDE_TITLE[tab]} newTab />
				</div>
				<div className="topbar-actions">
					{context.intelligence != null && (
						// In-house: grading follows the batch's Intelligence switch on the Results screen.
						<span
							className="badge info"
							data-tip={context.intelligence ? "Grading the intelligent answers" : "Grading the normal answers"}
							data-tip-desc={context.intelligence
								? "The answers by the team's marking rules (Decide), because Intelligence is on for this batch on the Results screen."
								: "The standard reading, where two answers to a question are both kept. Turn on Intelligence on the Results screen to grade the marking rules' answers."}
						>
							{context.intelligence ? "Intelligent answers" : "Normal answers"}
						</span>
					)}
					<span className={`save-state small ${dirty ? "dirty" : ""}`}>
						{dirty ? (
							<>
								<WarningCircle size={14} weight="fill" /> Unsaved changes
							</>
						) : everSaved ? (
							<>
								<CheckCircle size={14} weight="fill" /> Saved
							</>
						) : (
							"Not saved yet"
						)}
					</span>
					<Button size="sm" onClick={() => save()} loading={saving} disabled={!dirty && everSaved}>
						Save
					</Button>
					<Button size="sm" variant="primary" icon={<ChartBar size={14} />} onClick={grade} disabled={Boolean(gradeBlocker) || job?.state === "running"} title={gradeBlocker ?? undefined}>
						{job?.state === "running" ? "Grading…" : result ? "Grade again" : "Grade"}
					</Button>
				</div>
			</div>
			<div className="eval-tabs" role="tablist" aria-label="Evaluation steps">
				{tabs.map((item, index) => (
					<button key={item.key} type="button" role="tab" aria-selected={tab === item.key} className="eval-tab" onClick={() => setTab(item.key)}>
						<span className="eval-tab-step num">{index + 1}</span>
						{item.icon}
						<span>{item.label}</span>
						{item.note && <span className="eval-tab-note num">{item.note}</span>}
					</button>
				))}
			</div>
			<div className="eval-body" ref={bodyRef}>
				{context.intelligence != null && result?.meta?.intelligence != null && result.meta.intelligence !== context.intelligence && (
					<div className="page-inner wide" style={{ marginBottom: 16 }}>
						<Notice tone="warning" title="These grades use the other answers">
							They were made with the {result.meta.intelligence ? "intelligent" : "normal"} answers, but Intelligence is now {context.intelligence ? "on" : "off"} for this batch on the Results screen. Click <strong>Grade again</strong> to grade the {context.intelligence ? "intelligent" : "normal"} answers.
						</Notice>
					</div>
				)}
				{validation && (!validation.ok || validation.warnings.length > 0) && tab !== "results" && (
					<div className="page-inner wide" style={{ marginBottom: 16 }}>
						{!validation.ok ? (
							<Notice tone="error" title="These settings cannot be used yet">
								{validation.error}
							</Notice>
						) : (
							<Notice tone="info">{validation.warnings.slice(0, 3).join(" ")}</Notice>
						)}
					</div>
				)}
				{tab === "key" && (
					<div className="page-inner wide">
						<KeyTab context={context} config={config} update={update} activeSet={names.includes(activeSet) ? activeSet : names[0]} setActiveSet={setActiveSet} />
					</div>
				)}
				{tab === "marking" && (
					<div className="page-inner wide">
						<MarkingTab context={context} config={config} update={update} />
					</div>
				)}
				{tab === "grading" && (
					<div className="page-inner wide">
						<GradingTab context={context} config={config} update={update} />
					</div>
				)}
				{tab === "results" && (
					<ResultsTab
						context={context}
						result={result}
						loading={resultLoading}
						job={job}
						outputs={outputs}
						setOutputs={setOutputs}
						folder={folder}
						studentsView={studentsView}
						onGrade={grade}
						onCancel={cancelGrading}
						canGrade={!gradeBlocker && job?.state !== "running"}
						gradeBlocker={gradeBlocker}
						sheetTop={{
							columns: config.studentColumns,
							change: () => {
								showDetails.current = true;
								setTab("grading");
							},
						}}
					/>
				)}
			</div>
		</div>
	);
}
