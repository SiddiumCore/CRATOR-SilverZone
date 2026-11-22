import { ReactNode, useEffect, useMemo, useRef, useState } from "react";
import {
	ArrowRight,
	CaretRight,
	ChartBar,
	CheckCircle,
	Circle,
	ClockCounterClockwise,
	FileImage,
	FileXls,
	Flask,
	FolderOpen,
	Info,
	ListChecks,
	Play,
	Stop,
	ArrowsLeftRight,
	TerminalWindow,
	Warning,
} from "@phosphor-icons/react";
import {
	createSession, getActiveSessions, getCompressionStatus, getRecentLogs, getStatus, getSystemPaths, openOutput, startCompression, startRun,
	stopCompression, stopContactRun, stopRun, type CompressStatus, type HandwritingRecord, type Status, type SystemCapabilities,
} from "../api/agent";
import { errorMessage, isLicenceBlocked } from "../api/http";
import {
	listRuns, listTemplates, openRunPath, peekRun, pickFolder, saveCalibration,
	type BatchPlan, type Calibration, type FolderResults, type RunEntry, type TemplateSummary,
} from "../api/platform";
import { FALLBACK_WORKERS, PERFORMANCE_OPTIONS, PROCESSING_DEFAULTS, performanceHelp, sameValue, useRestoreDefaults, workerCount } from "../components/defaults";
import { GuideLink } from "../guide/GuideLink";
import { KeepEndName } from "../components/KeepEndName";
import { TemplateCard, TemplateFactChips, TemplateLightbox, TemplatePickerDialog } from "../components/TemplateGallery";
import { TestDialog } from "../components/TestDialog";
import { DEFAULT_LIGHT_MARKS, lightMarksLevel } from "../components/LightMarks";
import { DEFAULT_SECOND_MARK, secondMark } from "../components/SecondMark";
import { ReadingSettings } from "../components/ReadingSettings";
import { FinishSteps, runPanelTitle, SheetCountText, stopThrowsReadingAway } from "../components/RunSteps";
import { boxesHold, boxNames, handwritingOffer, handwritingOptions, plural, sheetCount } from "../lib/handwriting";
import { batchProgress } from "../lib/aiBatch";
import { sayFolderWindowOpen } from "../lib/folderWindow";
import { navigate, type Route } from "../lib/router";
import { formatDate, formatDuration, formatNumber, useApp, usePolling } from "../lib/store";
import { availableTemplateId } from "../lib/templateSelection";
import { BubbleCheck, Button, DefaultsButton, Dialog, EmptyState, Field, Notice, NumberStepper, Panel, PathPicker, ProgressBar, Segmented, Stat, Switch } from "../ui";
import { AiKeyDialog } from "../components/AiKey";
import { ScanMovesField, ScanMovesStatus } from "../components/ScanMoves";
import { planScans, type ScanPlan } from "../api/scanMoves";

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

/**
 * "<scans folder name> YYYY-MM-DD HH.MM": the folder a run makes with "New dated
 * folder for each run" (the agent names it the same way: src/generic/run_folders.py,
 * adding " (2)" if a run in the same minute made one already).
 */
function datedFolderName(inputName: string, now: Date): string {
	// eslint-disable-next-line no-control-regex
	const safe = inputName.replace(/[<>:"/\\|?*\u0000-\u001f]/g, "_").split(/\s+/).filter(Boolean).join(" ").slice(0, 80).replace(/[ .]+$/, "") || "Run";
	const pad = (value: number) => String(value).padStart(2, "0");
	return `${safe} ${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())} ${pad(now.getHours())}.${pad(now.getMinutes())}`;
}

/** The current time, updated each minute while `active` (for the dated folder name shown before a run). */
/** What happens to a batch read offline when it is done (the Process screen's "When the batch is done"). */
function afterHelp(choice: "batch" | "now" | "later"): string {
	if (choice === "batch")
		return "Every sheet's boxes set to AI go to Google in one batch, at half the price of reading them now. Google answers within minutes to hours (at most a day): CRATOR asks every 30 seconds while it reads, lays AI's answers over the offline readings as each part comes in, and then writes the result files. Results shows how far each batch is. You can process the next batch meanwhile.";
	if (choice === "now") return "Only the sheets with unsure handwriting go to AI, at once and at the full price. Results shows the reading.";
	return "Nothing goes to AI by itself. On the Results screen you can send the batch to Google (half price) or read its unsure sheets now.";
}

/** The "What to do" line: what Start does with the scans folder (SilverZone, 11 November 2026). */
function workHelp(read: boolean, copies: boolean, copyWorkers: number): string {
	const atOnce = `${copyWorkers} ${copyWorkers === 1 ? "image" : "images"} at a time`;
	if (read && copies)
		return `The sheets are read, and JPG copies of the TIFF and JPEG scans are made at the same time (${atOnce}, beside the bubble workers) in the output folder's Compressed Files folder, one folder per bundle. The scans are not changed.`;
	if (copies) return `Only JPG copies of the TIFF and JPEG scans are made (${atOnce}) in the output folder's Compressed Files folder, one folder per bundle. The sheets are not read and the scans are not changed.`;
	return "The sheets are read. Tick Compress scans to JPG to also make JPG copies of the scans.";
}

function useMinuteClock(active: boolean): Date {
	const [now, setNow] = useState(() => new Date());
	useEffect(() => {
		if (!active) return;
		setNow(new Date());
		let timer = window.setTimeout(function tick() {
			setNow(new Date());
			timer = window.setTimeout(tick, 60_000 - (Date.now() % 60_000) + 50);
		}, 60_000 - (Date.now() % 60_000) + 50);
		return () => window.clearTimeout(timer);
	}, [active]);
	return now;
}

export function ProcessPage({ route: _route }: { route: Route }) {
	const { prefs, setPrefs, toast, setReviewCount, ai, refreshAi, platform, licence, refreshLicenceStatus } = useApp();
	const [templates, setTemplates] = useState<TemplateSummary[]>([]);
	const [templatesLoaded, setTemplatesLoaded] = useState(false);
	const [capabilities, setCapabilities] = useState<SystemCapabilities | null>(null);
	const [pickerOpen, setPickerOpen] = useState(false);
	const [zoomIndex, setZoomIndex] = useState<number | null>(null);
	const [testOpen, setTestOpen] = useState(false);
	const [savingReading, setSavingReading] = useState(false);
	const [sessionId, setSessionId] = useState<string | null>(null);
	const [status, setStatus] = useState<Status | null>(null);
	const [starting, setStarting] = useState(false);
	const startingRef = useRef(false); // set at once, before any await (a state update arrives a render later)
	const [startError, setStartError] = useState<string | null>(null);
	// The batch's own name (owner, 9 November 2026: "give a name to the output ... to keep a tab on what's done").
	const [runLabel, setRunLabel] = useState("");
	const [recent, setRecent] = useState<RunEntry[]>([]);
	const samples = useRef<Array<{ t: number; n: number }>>([]);
	const startedAt = useRef<number | null>(null);
	// SilverZone (owner, 11 November 2026): the batch the scans folder makes in the output folder, named after its
	// bundles (agents with "bundleLayout"), and the JPG copies of the scans in its Compressed Files folder.
	const [plan, setPlan] = useState<ScanPlan | null>(null);
	const [planTick, setPlanTick] = useState(0);
	const [compress, setCompress] = useState<CompressStatus | null>(null);
	const [compressWatch, setCompressWatch] = useState(false);

	const template = templates.find((item) => item.id === prefs.templateId) ?? null;
	// Handwriting: As set in the template (default) | Offline only | Off, shown only for templates with
	// handwriting boxes (Offline only only when a box is set to AI: otherwise it reads the same).
	const offer = handwritingOffer(template, prefs.handwriting, ai.configured);
	const hasHandwriting = offer.zones > 0;
	const handwriting = offer.effective;
	// "Send unsure sheets to AI (cost saving)": every box is read offline first, then only the unsure ones
	// go to AI, from Results or by itself when the batch is done (owner, 1 November 2026).
	const unsureOnly = hasHandwriting && handwriting !== "off" && offer.offline > 0 && prefs.aiUnsureOnly;
	const shownChoice = unsureOnly ? "local" : handwriting;
	const [keyOpen, setKeyOpen] = useState(false);
	// The question asked before processing into a folder that holds results (a new folder, replace, or cancel);
	// with bundle names, before processing a batch the output folder already has (a copy, replace, or cancel).
	const [replaceAsk, setReplaceAsk] = useState<{ existing: FolderResults; folder: string; bundle: boolean; resolve: (choice: "new" | "replace" | null) => void } | null>(null);
	const askReplace = (existing: FolderResults, folder?: string) =>
		new Promise<"new" | "replace" | null>((resolve) => setReplaceAsk({ existing, folder: folder ?? outputDir ?? "", bundle: Boolean(folder), resolve }));
	const answerReplace = (choice: "new" | "replace" | null) => {
		replaceAsk?.resolve(choice);
		setReplaceAsk(null);
	};
	const running = Boolean(status && ACTIVE.has(status.state));
	const compressing = Boolean(compress && ACTIVE.has(compress.state));
	// Reading, or making JPG copies: the choices are locked and Start becomes Stop.
	const busy = running || compressing;

	useEffect(() => {
		listTemplates()
			.then((response) => {
				setTemplates(response.templates);
				setTemplatesLoaded(true);
				const selectedId = availableTemplateId(prefs.templateId, response.templates);
				if (selectedId !== prefs.templateId) {
					setPrefs({ templateId: selectedId });
				}
			})
			.catch((error) => toast("error", "Templates could not be loaded", errorMessage(error)));
		refreshAi(); // a key file changed since the app opened counts at once
		listRuns()
			.then((response) => setRecent(response.runs.slice(0, 5)))
			.catch(() => void 0);
		getActiveSessions()
			.then((response) => {
				// Only a processing run: a JPG compression from Tools also reports an active state, and the
				// screen showed it as a run for a moment (inspection W6).
				const active = response.sessions.find(
					(item) => ACTIVE.has(item.omrState ?? "") || ACTIVE.has(item.contactState ?? "") || (ACTIVE.has(item.state) && !item.compressState),
				);
				if (active) {
					setSessionId(active.sessionId);
					// Elapsed time keeps counting from the real start after leaving and coming back.
					if (active.startedAt) startedAt.current = active.startedAt * 1000;
					setStatus({ state: "running" });
				}
				// JPG copies still being made (with a batch, or alone): the same session; shown again.
				const copying = response.sessions.find((item) => ACTIVE.has(item.compressState ?? ""));
				if (copying && (!active || active.sessionId === copying.sessionId)) {
					setSessionId(copying.sessionId);
					setCompressWatch(true);
				}
			})
			.catch(() => void 0);
	}, []); // eslint-disable-line react-hooks/exhaustive-deps

	useEffect(() => {
		if (status?.state !== "done" && status?.state !== "error" && status?.state !== "stopped") return;
		setPlanTick((tick) => tick + 1); // the batch is in the output folder now
		if (licence?.enforced) void refreshLicenceStatus();
		listRuns()
			.then((response) => setRecent(response.runs.slice(0, 5)))
			.catch(() => void 0);
	}, [status?.state]);

	// The recommended worker count leaves room for the handwriting readers this run starts:
	// offline reader processes only when a box is read offline (agent/cpu_budget.py).
	const readsAi = offer.readsAi;
	const readsOffline = offer.readsOffline;
	// With JPG copies beside the reading, the agent keeps workers for them and recommends fewer bubble workers.
	const copiesBeside = prefs.compressJpg && prefs.readSheets;
	useEffect(() => {
		getSystemPaths(readsAi, copiesBeside, readsOffline)
			.then(setCapabilities)
			.catch(() => void 0);
	}, [readsAi, readsOffline, copiesBeside]);

	// SilverZone (owner, 11 November 2026): batches named after their bundles in the output folder's CSV, Excel and
	// Access folders; JPG copies of the scans in its Compressed Files folder, with the reading or alone.
	const bundleLayout = Boolean(capabilities?.features?.includes("bundleLayout"));
	const canCompress = bundleLayout && Boolean(capabilities?.features?.includes("processCompress"));
	const readSheets = !canCompress || prefs.readSheets;
	const compressJpg = canCompress && prefs.compressJpg;
	const defaultOutput = useMemo(() => {
		if (!capabilities) return null;
		// One output folder for every batch; before, a folder named after each scans folder.
		if (bundleLayout) return joinPath(capabilities.downloadsPath, "CRATOR Results");
		if (!prefs.inputDir) return null;
		return joinPath(capabilities.downloadsPath, "CRATOR Results", baseName(prefs.inputDir) || "Run");
	}, [capabilities, prefs.inputDir, bundleLayout]);
	const outputDir = prefs.outputDir || defaultOutput;
	// The scans read go to Processed_files / Error_files when the batch is done (SilverZone, 14 November 2026).
	const agentMoves = Boolean(capabilities?.features?.includes("fileMoves"));
	const agentResultCount = Boolean(capabilities?.features?.includes("resultCount"));
	const movesAsked = { on: agentMoves && prefs.moveScans && readSheets, processed: prefs.processedDir, errors: prefs.errorDir };
	useEffect(() => {
		if (!bundleLayout || !prefs.inputDir) {
			setPlan(null);
			return;
		}
		let cancelled = false;
		const input = prefs.inputDir;
		const timer = window.setTimeout(() => {
			planScans(input, outputDir, movesAsked)
				.then((next) => !cancelled && setPlan(next))
				.catch(() => !cancelled && setPlan(null));
		}, 150);
		return () => {
			cancelled = true;
			window.clearTimeout(timer);
		};
	}, [bundleLayout, prefs.inputDir, outputDir, planTick, movesAsked.on, prefs.processedDir, prefs.errorDir]); // eslint-disable-line react-hooks/exhaustive-deps
	// An older agent ignores "New dated folder for each run" (then results are replaced as before) and the handwriting choice.
	const datedAvailable = Boolean(capabilities?.features?.includes("newFolderPerRun"));
	const agentKnowsChoice = Boolean(capabilities?.features?.includes("handwritingEngine"));
	const agentKnowsTemplate = Boolean(capabilities?.features?.includes("handwritingTemplate"));
	const agentSendsUnsure = Boolean(capabilities?.features?.includes("aiUnsureAfter"));
	const agentBatches = Boolean(capabilities?.features?.includes("aiBatch"));
	const agentLabels = Boolean(capabilities?.features?.includes("runLabel"));
	// When the batch is done: a Google batch (half price, every sheet's boxes set to AI), the unsure sheets
	// now (full price), or later from Results. An agent without Google batches sends the unsure sheets now.
	const afterChoice: "batch" | "now" | "later" = !prefs.aiUnsureAuto ? "later" : prefs.aiAfter === "batch" && agentBatches ? "batch" : "now";
	const sendsAfter = unsureOnly && ai.configured && afterChoice !== "later" && (afterChoice === "batch" ? agentBatches : agentSendsUnsure);
	const sendsUnsureAfter = sendsAfter && afterChoice === "now";
	const dated = datedAvailable && !bundleLayout && prefs.outputMode === "dated";
	const now = useMinuteClock(dated && !running);
	const datedName = prefs.inputDir ? datedFolderName(baseName(prefs.inputDir), now) : null;
	const maxWorkers = capabilities?.max_omr_threads ?? 8;
	const recommendedWorkers = Math.min(maxWorkers, capabilities?.recommended_omr_threads ?? FALLBACK_WORKERS);
	const workers = workerCount(prefs.workersMode, prefs.workers, recommendedWorkers, maxWorkers);
	// Before the agent's capabilities arrive this computer's limits are not known yet (the fallback is 8):
	// the agent then chooses, clamping any request to this computer, instead of a run with 8 workers
	// (inspection W6). Balanced: its recommendation; Maximum: as many as allowed; Custom: the number chosen.
	const requestedWorkers = (): number | undefined => {
		if (capabilities) return workers;
		if (prefs.workersMode === "custom") return prefs.workers ?? undefined;
		return prefs.workersMode === "maximum" ? 4096 : undefined;
	};

	// "Use defaults" for the Output panel: result files, handwriting and processing performance.
	const restoreDefaults = useRestoreDefaults();
	const handwritingIsDefault =
		!hasHandwriting ||
		(handwriting === handwritingOffer(template, PROCESSING_DEFAULTS.handwriting, ai.configured).effective &&
			prefs.aiUnsureOnly === PROCESSING_DEFAULTS.aiUnsureOnly &&
			prefs.aiUnsureAuto === PROCESSING_DEFAULTS.aiUnsureAuto &&
			prefs.aiAfter === PROCESSING_DEFAULTS.aiAfter);
	const outputIsDefault = sameValue(prefs.formats, PROCESSING_DEFAULTS.formats) && prefs.workersMode === PROCESSING_DEFAULTS.workersMode && handwritingIsDefault;
	const restoreOutputDefaults = () => {
		const previous = { formats: prefs.formats, handwriting: prefs.handwriting, workersMode: prefs.workersMode, workers: prefs.workers, aiUnsureOnly: prefs.aiUnsureOnly, aiUnsureAuto: prefs.aiUnsureAuto, aiAfter: prefs.aiAfter };
		restoreDefaults(
			() =>
				setPrefs({
					formats: [...PROCESSING_DEFAULTS.formats],
					handwriting: PROCESSING_DEFAULTS.handwriting,
					workersMode: PROCESSING_DEFAULTS.workersMode,
					workers: PROCESSING_DEFAULTS.workers,
					aiUnsureOnly: PROCESSING_DEFAULTS.aiUnsureOnly,
					aiUnsureAuto: PROCESSING_DEFAULTS.aiUnsureAuto,
					aiAfter: PROCESSING_DEFAULTS.aiAfter,
				}),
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

	usePolling(
		async () => {
			if (!sessionId) return;
			try {
				const next = await getCompressionStatus(sessionId, false);
				setCompress(next.state === "idle" ? null : next);
				if (!ACTIVE.has(next.state)) setCompressWatch(false);
			} catch {
				/* transient while the agent is busy */
			}
		},
		1000,
		compressWatch && Boolean(sessionId),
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
			if (sayFolderWindowOpen(error, toast)) return;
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

	const chooseWorkersMode = (mode: typeof prefs.workersMode) => {
		// Custom starts from the count in use, so switching to it changes nothing yet.
		setPrefs(mode === "custom" && prefs.workers === null ? { workersMode: mode, workers } : { workersMode: mode });
	};

	/** What every run sends besides its folders. */
	const runOptions = () => ({
		templateId: template?.id,
		inputDirPath: prefs.inputDir ?? undefined,
		numThreads: requestedWorkers(),
		outputFormats: prefs.formats,
		// A run that reads nothing (only AI can read the boxes) still records them as
		// left blank (the finished panel says so).
		...handwritingRequest(),
		infoThreads: prefs.infoThreads,
		aiUnsureAfter: sendsUnsureAfter,
		...(agentBatches ? { aiAfter: sendsAfter ? afterChoice as "batch" | "now" : "off" as const } : {}),
		...(agentLabels && runLabel.trim() ? { runLabel: runLabel.trim() } : {}),
		handwritingDevice: prefs.handwritingCard,
		printedReadOnce: prefs.printedReadOnce,
	});

	/**
	 * SilverZone: the batch is named after its bundles (checked again now: the folder may have changed), saved in the
	 * output folder's CSV, Excel and Access folders; a batch already there is replaced or saved as a copy, as chosen.
	 * JPG copies go to Compressed Files with the reading, or alone (Read the sheets off).
	 */
	const startBundles = async (input: string, root: string) => {
		const fresh = await planScans(input, root, movesAsked);
		setPlan(fresh);
		if (fresh.outputProblem) {
			setStartError(fresh.outputProblem);
			return;
		}
		const moveScans = movesAsked.on && !fresh.movesOff;
		if (fresh.scansBusy || (moveScans && fresh.moveProblem)) {
			setStartError(fresh.scansBusy ?? fresh.moveProblem ?? null);
			return;
		}
		if (!readSheets) {
			const id = sessionId ?? (await createSession());
			setSessionId(id);
			setCompress(await startCompression(id, { inputDirPath: input, outputDirPath: root, bundleLayout: true }));
			setCompressWatch(true);
			return;
		}
		if (!fresh.name) {
			setStartError(fresh.problem ?? "The batch could not be named after its bundles.");
			return;
		}
		let batchName = fresh.name;
		if (fresh.existing?.exists) {
			const choice = await askReplace(fresh.existing, fresh.dir ?? joinPath(root, "Batches", fresh.name));
			if (!choice) return;
			if (choice === "new" && fresh.existing.suggestionName) batchName = fresh.existing.suggestionName;
		}
		const id = sessionId ?? (await createSession());
		setSessionId(id);
		samples.current = [];
		startedAt.current = Date.now();
		const started = await startRun(id, {
			...runOptions(), outputDirPath: root, bundleLayout: true, batchName, compressJpg,
			...(moveScans ? { moveScans, processedDir: prefs.processedDir, errorDir: prefs.errorDir } : {}),
		});
		setRunLabel("");
		setStatus({ state: "running", omrState: "preparing", progress: { processed: 0, total: 0, remaining: 0, percent: 0 } });
		if (started.compression) {
			setCompress(started.compression);
			setCompressWatch(true);
		} else if (compressJpg && started.compressError) {
			toast("error", "JPG copies could not start", started.compressError);
		}
		if (licence?.enforced) void refreshLicenceStatus();
	};

	const start = async () => {
		// One start at a time: a double click, or a second click while the output folder is checked,
		// must not process the same batch twice into the same folder (inspection W1).
		if ((readSheets && !template) || !prefs.inputDir || !outputDir || startingRef.current) return;
		startingRef.current = true;
		setStarting(true);
		setStartError(null);
		// Where this run writes: the chosen folder, or a new one beside it when that one holds results.
		let target = outputDir;
		try {
			if (bundleLayout) {
				try {
					await startBundles(prefs.inputDir, outputDir);
				} catch (error) {
					if (!isLicenceBlocked(error)) setStartError(errorMessage(error, readSheets ? "Processing could not start." : "JPG compression could not start."));
				}
				return;
			}
			// Warn before replacing any results (owner, 1 November 2026: a second bundle processed into the
			// same folder replaced the first one's files), and offer a new folder beside it. A new dated
			// folder replaces nothing.
			if (!dated) {
				try {
					const existing = await peekRun(outputDir);
					if (existing.exists) {
						const choice = await askReplace(existing);
						if (!choice) return;
						if (choice === "new" && existing.suggestion) target = existing.suggestion;
					}
				} catch {
					/* the check is advisory */
				}
			}
			try {
				const id = sessionId ?? (await createSession());
				setSessionId(id);
				samples.current = [];
				startedAt.current = Date.now();
				await startRun(id, { ...runOptions(), outputDirPath: target, newFolderPerRun: dated });
				setRunLabel("");
				setStatus({ state: "running", omrState: "preparing", progress: { processed: 0, total: 0, remaining: 0, percent: 0 } });
				if (licence?.enforced) void refreshLicenceStatus();
			} catch (error) {
				if (!isLicenceBlocked(error)) setStartError(errorMessage(error, "Processing could not start."));
			}
		} finally {
			startingRef.current = false;
			setStarting(false);
		}
	};

	/** Stop pressed while every sheet is read and the reading waits to be put in place (another writer has the result
	 * files): asked once, since Stop then throws a whole reading away (review F11). */
	const [askStopRead, setAskStopRead] = useState(false);
	/** Stop: the reading and the JPG copies made with it (or the JPG copies alone). */
	const stop = async (confirmed = false) => {
		if (!sessionId) return;
		if (!confirmed && stopThrowsReadingAway(status, running)) {
			setAskStopRead(true);
			return;
		}
		setAskStopRead(false);
		try {
			if (running) setStatus(await stopRun(sessionId));
			if (compressing) setCompress(await stopCompression(sessionId));
		} catch (error) {
			toast("error", "Could not stop", errorMessage(error));
		}
	};

	const stopCopies = async () => {
		if (!sessionId) return;
		try {
			setCompress(await stopCompression(sessionId));
		} catch (error) {
			toast("error", "Could not stop the JPG copies", errorMessage(error));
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

	/**
	 * The handwriting fields of the run request. Each box is read the way it is set in the
	 * template; "Offline only" sends no box to AI. An agent of round 4 knows only "local" /
	 * "ai" / "off", and its "ai" read every box with AI: it is never sent. Without
	 * handwritingEngine an agent reads each box as the template sets it when
	 * extractContactInfo is on, which an older agent refuses without an AI key. While the
	 * agent's features are not known yet, the current contract is used (an older agent then
	 * refuses "template" with a message instead of reading less than was chosen).
	 */
	const handwritingRequest = (): { handwritingEngine?: "template" | "local" | "off"; extractContactInfo: boolean } => {
		if (unsureOnly && (agentKnowsChoice || !capabilities)) return { handwritingEngine: "local", extractContactInfo: true };
		if (agentKnowsTemplate || !capabilities) return { handwritingEngine: handwriting, extractContactInfo: handwriting !== "off" };
		if (agentKnowsChoice) {
			if (handwriting === "template" && offer.readsAi) return { extractContactInfo: true };
			return { handwritingEngine: handwriting === "off" ? "off" : "local", extractContactInfo: handwriting !== "off" };
		}
		return { extractContactInfo: handwriting === "template" ? offer.readsAi || offer.aiBoxes === 0 : handwriting === "local" && offer.aiBoxes === 0 };
	};

	// The output folder is one of CRATOR's own folders (a highlighted .crator.prev in the folder window, the CSV folder ...).
	const outputProblem = bundleLayout && prefs.inputDir ? plan?.outputProblem ?? null : null;
	// The scans of the last batch are still being moved out, or the chosen folders cannot take them.
	const movesBlock = Boolean(plan?.scansBusy || (movesAsked.on && !plan?.movesOff && plan?.moveProblem));
	const canStart = bundleLayout
		? Boolean(prefs.inputDir && outputDir && !busy && !savingReading && !outputProblem && !movesBlock && (!readSheets || (template && !template.problem && plan?.name)))
		: Boolean(template && prefs.inputDir && outputDir && !running && !savingReading && !template.problem);
	const templateChanged = (saved: TemplateSummary) => {
		setTemplates((current) => [...current.filter((item) => item.id !== saved.id), saved]);
		setPrefs({ templateId: saved.id });
	};
	const outputName = bundleLayout
		? readSheets ? plan?.name ?? (plan?.problem ? "not ready" : "…") : "Compressed Files"
		: dated ? datedName : baseName(outputDir);

	// What the chosen reading does with the boxes set to Offline and set to AI (one plain line),
	// and which boxes it leaves blank, naming them.
	const aiOnlyNames = offer.aiOnly.map((zone) => zone.name);
	const aiOnly = aiOnlyNames.length;
	const them = aiOnly === 1 ? "it" : "them";
	const readers = `${capabilities?.offline_handwriting_reserve || "a few"} reader processes`;
	// As set in the template while AI is not set up: the boxes set to AI are read offline, or stay blank (one line, with the link).
	const noAiLine = shownChoice === "template" && offer.aiBoxes > 0 && !ai.configured;
	const handwritingHelp =
		shownChoice === "local"
			? `${unsureOnly ? "First, no AI" : "No AI this run"}: boxes set to Offline, and boxes set to AI that hold one value or have a box for each value, are read on this computer by ${readers} beside the bubble workers. Free; nothing leaves this computer.`
			: shownChoice === "template"
				? offer.aiBoxes === 0
					? `Every handwriting box on this template is set to Offline: read on this computer by ${readers} beside the bubble workers. Free; nothing leaves this computer.`
					: noAiLine
						? aiOnly === 0
							? "AI is not set up, so the boxes set to AI are read offline."
							: aiOnly === offer.aiBoxes
								? `AI is not set up, so ${boxNames(aiOnlyNames)} (several values, which only AI can read) ${aiOnly === 1 ? "stays" : "stay"} blank.`
								: `AI is not set up: the other boxes set to AI are read offline, and ${boxNames(aiOnlyNames)} (several values, which only AI can read) ${aiOnly === 1 ? "stays" : "stay"} blank.`
						: offer.offlineBoxes > 0
							? "Boxes set to Offline are read on this computer; boxes set to AI are read with AI: one request per sheet, using your AI key."
							: "Every handwriting box on this template is set to AI: read with AI beside bubble reading, one request per sheet, using your AI key."
				: "Handwriting columns stay blank. You can read them later on the Results screen.";
	const skippedNote = shownChoice === "local" && aiOnly > 0 ? `${boxesHold(aiOnlyNames)} several values, which only AI can read: ${aiOnly === 1 ? "it stays" : "they stay"} blank.${ai.configured ? (unsureOnly ? ` Turn off “Send unsure sheets to AI” to read ${them} with AI.` : ` Choose As set in the template to read ${them} with AI.`) : ""}` : null;

	// Windows refuses long paths mid-run: the agent checks the results folder (with the dated
	// folder when there is one) against 180 characters; the checklist says it before Start.
	const finalOutput = bundleLayout
		? outputDir && readSheets && plan?.name ? joinPath(outputDir, "Batches", plan.name) : outputDir
		: dated && outputDir && datedName ? joinPath(outputDir, datedName) : outputDir;
	// The batch a scans folder makes cannot be named (a folder that is not a bundle, sheets outside the bundle folders).
	const planProblem = bundleLayout && readSheets && prefs.inputDir ? plan?.problem ?? null : null;
	const copyWorkers = readSheets ? Math.max(1, capabilities?.jpg_worker_reserve ?? 1) : capabilities?.jpgOnlyWorkers ?? 1;
	const pathOverBy = platform === "windows" && finalOutput ? finalOutput.length - 180 : 0;
	const readsWorkers = capabilities?.offline_handwriting_reserve ? "offline" : capabilities?.gemini_crop_reserve ? "ai" : null;

	return (
		<div className="page">
			<div className="page-inner">
				<div className="page-head">
					<div>
						<div className="page-title">
							<h1>Process sheets</h1>
							<GuideLink id="process" title="Process sheets" size="md" />
						</div>
						<p className="lede">
							{bundleLayout
								? "Choose a template and a folder of scanned bundles. CRATOR reads every bubble, barcode and handwriting zone, then writes CSV, Excel and Access results named after the bundles. It can also make JPG copies of the scans."
								: "Choose a template and a folder of scanned sheets. CRATOR reads every bubble, barcode and handwriting zone, then writes CSV and Excel results you can review and grade."}
						</p>
					</div>
				</div>
				<div className="split">
					<div className="col gap-4">
						<Panel
							className="process-template"
							title="Template"
							subtitle="Where everything sits on the sheet"
							actions={
								<>
									<Button
										size="sm" icon={<Flask size={14} />} onClick={() => setTestOpen(true)}
										disabled={!template || Boolean(template?.problem) || running || savingReading}
										title={running ? "Wait for the current run to finish" : undefined}
									>
										Test on samples
									</Button>
									<Button
										size="sm" icon={<ArrowsLeftRight size={14} />} onClick={() => setPickerOpen(true)}
										disabled={running || savingReading} title={running ? "Wait for the current run to finish" : undefined}
									>
										Change
									</Button>
								</>
							}
						>
							{template ? (
								<div className="current-template">
									<TemplateCard template={template} onZoom={() => setZoomIndex(Math.max(0, templates.findIndex((item) => item.id === template.id)))} />
									<div className="col gap-3">
										<div className="col gap-2">
											<h2>{template.name}</h2>
											<TemplateFactChips template={template} />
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
							<TemplateReading
								template={template} locked={running || starting}
								onTemplateChanged={templateChanged} onBusyChange={setSavingReading}
							/>
						</Panel>

						<Panel title="Sheets" subtitle="Scans can be JPG, PNG, TIFF, BMP or WEBP; sub-folders are included">
							<div className="col gap-4">
								<Field label="Scanned sheets folder">
									<PathPicker value={prefs.inputDir} placeholder="Choose the folder with scanned sheets" onPick={() => chooseFolder("input")} disabled={busy} />
								</Field>
								{canCompress && (
									<Field label="What to do" help={workHelp(readSheets, compressJpg, copyWorkers)}>
										<div className="row wrap gap-6">
											<BubbleCheck
												square checked={readSheets} label="Read the sheets"
												onChange={(on) => setPrefs({ readSheets: on })}
												disabled={busy || (readSheets && !compressJpg)}
											/>
											<BubbleCheck
												square checked={compressJpg} label="Compress scans to JPG"
												onChange={(on) => setPrefs({ compressJpg: on })}
												disabled={busy || (compressJpg && !readSheets)}
											/>
										</div>
									</Field>
								)}
								{bundleLayout && readSheets && prefs.inputDir && (
									<BatchLine key={planTick} plan={plan} input={prefs.inputDir} resultCount={agentResultCount} />
								)}
								{agentMoves && bundleLayout && (readSheets ? (
									<Field label="Scans after reading">
										<ScanMovesField plan={prefs.inputDir ? plan : null} disabled={busy} />
									</Field>
								) : (
									<p className="field-help">Nothing is moved when only JPG copies are made.</p>
								))}
								{agentLabels && readSheets && (
									<Field label="Name (optional)" htmlFor="run-label" help="Shown on the Results screen, so you can tell your batches apart. The folder and the result files keep their names. You can change it on the Results screen.">
										<input
											id="run-label"
											className="input"
											value={runLabel}
											maxLength={120}
											placeholder="For example: Delhi schools, day 2"
											onChange={(event) => setRunLabel(event.target.value)}
											disabled={busy}
										/>
									</Field>
								)}
								<Field
									label={bundleLayout ? "Output folder" : "Save results to"}
									help={
										bundleLayout
											? `${readSheets ? "Each batch's files go to the CSV, Excel and Access folders here, named after its bundles; CRATOR keeps its record of the batch in Batches." : "The JPG copies go to the Compressed Files folder here."}${compressJpg && readSheets ? " JPG copies go to Compressed Files, one folder per bundle." : ""}${prefs.outputDir ? "" : " Default: Downloads > CRATOR Results."}`
											: dated
											? datedName && outputDir
												? `Each run gets a new folder inside it, for example “${datedName}”. Earlier results are kept.`
												: "Choose the scanned sheets folder first. Each run then gets a new folder inside the results folder, named after the scans folder and the date and time."
											: prefs.outputDir
												? "Results in this folder are replaced when you run again."
												: defaultOutput
													? "Default: a folder named after the input, inside Downloads > CRATOR Results."
													: "Choose the scanned sheets folder first. Results then go to a folder named after it, inside Downloads > CRATOR Results, unless you choose another folder here."
									}
								>
									<PathPicker
										value={prefs.outputDir}
										placeholder={defaultOutput ? defaultOutput : "Choose an input folder first"}
										onPick={() => chooseFolder("output")}
										onClear={prefs.outputDir ? () => setPrefs({ outputDir: null }) : undefined}
										disabled={busy}
									/>
									{outputProblem && (
										<Notice tone="warning" title="Choose another output folder">
											{outputProblem}
										</Notice>
									)}
									{datedAvailable && !bundleLayout && (
										<Segmented
											size="sm"
											ariaLabel="When you process again"
											value={prefs.outputMode}
											onChange={(outputMode) => setPrefs({ outputMode })}
											disabled={running}
											options={[
												{ value: "replace", label: "Replace previous results", tip: "Replace previous results", tipDesc: "Each run writes into this folder. Results reviewed or graded there are kept as a backup until the next run, and CRATOR asks first." },
												{ value: "dated", label: "New dated folder for each run", tip: "New dated folder for each run", tipDesc: "Each run writes into a new folder inside this one, named after the scans folder with the date and time. Nothing is replaced." },
											]}
										/>
									)}
								</Field>
							</div>
						</Panel>

						{readSheets && (
						<Panel title="Output" actions={<DefaultsButton onClick={restoreOutputDefaults} isDefault={outputIsDefault} disabled={running} disabledReason="Settings are locked while sheets are being processed" what="the output settings" />}>
							<div className="col gap-4">
								<div className="col gap-2">
									<div className="row wrap gap-6">
										<BubbleCheck square checked label="CSV" onChange={() => void 0} disabled />
										<BubbleCheck square checked={prefs.formats.includes("xlsx")} label="Excel (.xlsx)" onChange={(on) => toggleFormat("xlsx", on)} disabled={busy} />
										<BubbleCheck square checked={prefs.formats.includes("accdb")} label="Access (.accdb)" onChange={(on) => toggleFormat("accdb", on)} disabled={busy} />
									</div>
									{bundleLayout && (
										<p className="field-help">
											Each type goes to its own folder in the output folder: CSV, {prefs.formats.includes("xlsx") ? "Excel, " : ""}
											{prefs.formats.includes("accdb") ? "Access, " : ""}made when it is first needed.
										</p>
									)}
								</div>
								{hasHandwriting && (
									<Field label="Handwriting">
										{offer.choosable ? (
											<>
												<Segmented
													ariaLabel="Handwriting"
													value={handwriting}
													onChange={(value) => setPrefs({ handwriting: value })}
													disabled={running}
													options={handwritingOptions(offer, ai.configured, offer.offline === 0 ? `No handwriting box on this template can be read offline: ${offer.zones === 1 ? "it holds" : "each holds"} several values.` : undefined)}
												/>
												<p className="field-help">
													{handwritingHelp}
													{noAiLine && (
														<>
															{" "}
															<button type="button" className="link-button" onClick={() => setKeyOpen(true)}>
																Add an AI key
															</button>{" "}
															to read {offer.aiBoxes === 1 ? "it" : "them"} with AI.
														</>
													)}
												</p>
												{skippedNote && (
													<p className="field-help hw-note">
														<Info size={13} weight="fill" aria-hidden />
														<span>{skippedNote}</span>
													</p>
												)}
												{handwriting !== "off" && offer.offline > 0 && (
													<div className="col gap-2 hw-unsure">
														<Switch
															checked={prefs.aiUnsureOnly}
															onChange={(on) => setPrefs({ aiUnsureOnly: on })}
															disabled={running}
															label={agentBatches ? "Read offline first, then send to AI" : "Send unsure sheets to AI (cost saving)"}
															description={
																agentBatches
																	? "Every handwriting box is read offline first, free. Then AI reads the sheets, as chosen below."
																	: "Every handwriting box is read offline first, free. Then only the sheets with unsure handwriting go to AI, one request per such sheet: Results offers it, and lists those sheets."
															}
														/>
														{prefs.aiUnsureOnly && agentBatches && (
															<Field label="When the batch is done" help={afterHelp(afterChoice)}>
																<Segmented
																	size="sm"
																	ariaLabel="When the batch is done"
																	value={afterChoice}
																	onChange={(value) => setPrefs(value === "later" ? { aiUnsureAuto: false } : { aiUnsureAuto: true, aiAfter: value })}
																	disabled={running || !ai.configured}
																	options={[
																		{ value: "batch", label: "Google batch, half price", tip: "Google batch, half price", tipDesc: "Every sheet's boxes set to AI go to Google in one batch at half the price. The answers come within minutes to hours (at most a day); CRATOR asks Google every 30 seconds while it reads, and the result files are written when they are in." },
																		{ value: "now", label: "Unsure sheets now", tip: "Unsure sheets now", tipDesc: "Only the sheets with unsure handwriting go to AI at once, at the full price." },
																		{ value: "later", label: "Later, from Results", tip: "Later, from Results", tipDesc: "Nothing goes to AI by itself: the Results screen offers it." },
																	]}
																/>
															</Field>
														)}
														{prefs.aiUnsureOnly && !agentBatches && (
															<BubbleCheck
																square
																checked={prefs.aiUnsureAuto && ai.configured && agentSendsUnsure}
																onChange={(on) => setPrefs({ aiUnsureAuto: on })}
																disabled={running || !ai.configured || !agentSendsUnsure}
																label="Send them to AI automatically when the batch is done"
															/>
														)}
														{prefs.aiUnsureOnly && !ai.configured && (
															<p className="field-help hw-note">
																<Info size={13} weight="fill" aria-hidden />
																<span>
																	This computer has no AI key yet: the batch is read offline, and nothing goes to AI until a key is added.{" "}
																	<button type="button" className="link-button" onClick={() => setKeyOpen(true)}>
																		Add an AI key
																	</button>
																</span>
															</p>
														)}
													</div>
												)}
											</>
										) : (
											<p className="small secondary-text hw-note">
												<Info size={14} weight="fill" aria-hidden />
												<span>
													{boxesHold(aiOnlyNames)} several values, which only AI can read, so {aiOnly === 1 ? "its columns are" : "their columns are"} left blank.{" "}
													<button type="button" className="link-button" onClick={() => setKeyOpen(true)}>
														Add an AI key
													</button>{" "}
													to read {them}.
												</span>
											</p>
										)}
									</Field>
								)}
								<Field label="Processing performance" help={performanceHelp(prefs.workersMode, workers, maxWorkers, { reading: readsWorkers })}>
									<div className="row wrap gap-3">
										<Segmented ariaLabel="Processing performance" value={prefs.workersMode} onChange={chooseWorkersMode} disabled={running} options={PERFORMANCE_OPTIONS} />
										{prefs.workersMode === "custom" && <NumberStepper value={workers} onChange={(value) => setPrefs({ workers: value })} min={1} max={maxWorkers} ariaLabel="Workers" disabled={running} />}
									</div>
								</Field>
							</div>
						</Panel>
						)}

						{startError && <Notice tone="error">{startError}</Notice>}
						<div className="start-bar">
							<div className="col" style={{ gap: 2, minWidth: 0 }}>
								<strong>{!readSheets ? "JPG copies of the scans" : template ? template.name : "No template selected"}</strong>
								{prefs.inputDir ? (
									<span className="small muted start-path" title={`${prefs.inputDir} → ${bundleLayout ? (readSheets ? finalOutput ?? "" : joinPath(outputDir ?? "", "Compressed Files")) : dated && outputDir && datedName ? joinPath(outputDir, datedName) : outputDir ?? ""}`}>
										<span className="truncate start-from">{baseName(prefs.inputDir)}</span>
										<span className="start-arrow">→</span>
										<KeepEndName name={outputName ?? ""} />
									</span>
								) : (
									<span className="small muted truncate">Choose the scanned sheets folder to begin</span>
								)}
							</div>
							{busy ? (
								<Button size="lg" variant="danger" icon={<Stop size={16} weight="fill" />} onClick={() => void stop()} disabled={(!running || status?.state === "stopping") && (!compressing || compress?.state === "stopping")}>
									Stop
								</Button>
							) : (
								<Button size="lg" variant="primary" icon={readSheets ? <Play size={16} weight="fill" /> : <FileImage size={16} weight="fill" />} onClick={start} loading={starting} disabled={!canStart}>
									{readSheets ? "Start processing" : "Start compression"}
								</Button>
							)}
						</div>
					</div>

					<div className="col gap-4 sticky-col">
						{compress && <CopiesPanel compress={compress} reading={running} sessionId={sessionId} onStop={stopCopies} />}
						{!(compressing && !running && (!status || status.state === "idle")) && (
						<RunPanel
							status={status}
							running={running}
							rate={rate}
							startedAt={startedAt.current}
							sessionId={sessionId}
							onStopHandwriting={stopHandwriting}
							idle={
								<ul className="ready-list" aria-label="Before you start">
									{readSheets && (
									<ReadyItem
										done={Boolean(template && !template.problem)}
										label="Template"
										value={template ? (template.problem ? `${template.name}: cannot be used` : template.name) : templatesLoaded ? "Not chosen" : "…"}
										problem={Boolean(template?.problem)}
										action={!template && templatesLoaded && templates.length > 0 ? { label: "Choose", onClick: () => setPickerOpen(true) } : undefined}
									/>
									)}
									<ReadyItem
										done={Boolean(prefs.inputDir)}
										label="Scanned sheets folder"
										value={prefs.inputDir ? baseName(prefs.inputDir) : "Not chosen"}
										title={prefs.inputDir ?? undefined}
										action={!prefs.inputDir ? { label: "Choose", onClick: () => void chooseFolder("input") } : undefined}
									/>
									{bundleLayout && readSheets && prefs.inputDir && (
										<ReadyItem
											done={Boolean(plan?.name)}
											problem={Boolean(planProblem)}
											label="Batch name"
											value={planProblem ? "Not ready: see the scanned sheets folder above." : plan?.name ?? "\u2026"}
										/>
									)}
									{agentMoves && bundleLayout && readSheets && prefs.inputDir && (
										<ReadyItem
											done={!movesBlock}
											problem={movesBlock}
											label="Scans after reading"
											value={plan?.scansBusy ? "Waiting: the last batch's scans are being moved" : !prefs.moveScans || plan?.movesOff ? "Left where they are" : plan?.moveProblem ? "Choose other folders" : "Moved to Processed_files and Error_files"}
										/>
									)}
									<ReadyItem
										done={Boolean(outputDir) && pathOverBy <= 0 && !outputProblem}
										problem={pathOverBy > 0 || Boolean(outputProblem)}
										label={bundleLayout ? "Output folder" : "Results folder"}
										value={
											outputProblem
												? "Not an output folder: see Output folder above."
												: pathOverBy > 0
												? `Path too long for Windows${dated ? " once the dated folder is added" : bundleLayout && readSheets ? " with this batch's name" : ""}: shorten it by ${plural(pathOverBy, "character")}.`
												: bundleLayout && outputDir
													? prefs.outputDir ? baseName(outputDir) : `${baseName(outputDir)} (default)`
												: !outputDir
													? "Follows the scanned sheets folder"
													: dated
														? `New dated folder in ${baseName(outputDir)}`
														: prefs.outputDir
															? baseName(outputDir)
															: `${baseName(outputDir)} (default)`
										}
										title={finalOutput ?? undefined}
									/>
								</ul>
							}
						/>
						)}
						{/* When the scans have moved out, the scans folder is looked at again: its count, and Start (it waited for the move). */}
						{agentMoves && status?.state === "done" && status.runDir && <ScanMovesStatus dir={status.runDir} panel onSettled={() => setPlanTick((tick) => tick + 1)} />}
						{!running && (
							<Panel
								title="Recent results"
								actions={
									<Button size="sm" variant="ghost" onClick={() => navigate("results")}>
										All results
										<ArrowRight size={14} />
									</Button>
								}
							>
								{recent.length ? (
									<div className="recent-list">
										{recent.map((run) => {
											const flagged = (run.counts?.review ?? 0) + (run.counts?.error ?? 0);
											return (
												<button key={run.dir} type="button" className="recent-item" onClick={() => navigate("results", { dir: run.dir })}>
													<ClockCounterClockwise size={16} className="muted recent-icon" />
													<div className="col grow" style={{ gap: 0, minWidth: 0 }}>
														<KeepEndName name={run.label || run.name} />
														<span className="xsmall muted">
															{sheetCount(run.counts?.total)} · {formatDate(run.created)}
															{run.aiBatch && ["packing", "sending", "waiting", "reading", "finishing"].includes(run.aiBatch.state)
																? ` · AI ${Math.round((100 * (batchProgress(run.aiBatch)?.value ?? 0)) / Math.max(1, batchProgress(run.aiBatch)?.max ?? 1))}%`
																: ""}
														</span>
													</div>
													{flagged ? (
														<span className="badge review">
															{formatNumber(flagged)}
															<span className="sr-only"> to review</span>
														</span>
													) : (
														<span className="badge ok">OK</span>
													)}
													<CaretRight size={14} className="recent-caret" aria-hidden />
												</button>
											);
										})}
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
					aiBoxes={offer.aiBoxes}
					onProceed={
						prefs.inputDir
							? () => {
									setTestOpen(false);
									void start();
								}
							: undefined
					}
					onTemplateChanged={templateChanged}
				/>
			)}
			{replaceAsk && <ReplaceResultsDialog ask={replaceAsk} onAnswer={answerReplace} />}
			{askStopRead && <StopReadDialog onKeep={() => setAskStopRead(false)} onStop={() => void stop(true)} />}
			<AiKeyDialog
				open={keyOpen}
				onClose={() => setKeyOpen(false)}
				title="Add an AI key"
				description="Handwriting boxes set to AI are read offline (or left blank when they hold several values) until a key is added."
			/>
		</div>
	);
}

/** Both reading choices are saved with the template, using the calibration copy rule. */
function TemplateReading({
	template, locked, onTemplateChanged, onBusyChange,
}: {
	template: TemplateSummary | null;
	locked: boolean;
	onTemplateChanged: (template: TemplateSummary) => void;
	onBusyChange: (busy: boolean) => void;
}) {
	const { toast } = useApp();
	const [preview, setPreview] = useState<(Calibration & { id: string }) | null>(null);
	const [saveState, setSaveState] = useState<"idle" | "saving" | "saved">("idle");
	const busy = useRef(false);
	const lockedNow = useRef(locked);
	lockedNow.current = locked;
	const savedTimer = useRef<number | undefined>();
	useEffect(() => () => window.clearTimeout(savedTimer.current), []);
	const light = lightMarksLevel(preview?.id === template?.id ? preview?.lightMarks : template?.lightMarks);
	const second = secondMark(preview?.id === template?.id ? preview?.secondMark : template?.secondMark);
	const reason = locked ? "Settings are locked while sheets are being processed"
		: saveState === "saving" ? "The reading settings are being saved"
		: !template ? "Choose a template first"
		: template.problem ? template.problem : undefined;
	const disabled = Boolean(reason);
	const isDefault = light === DEFAULT_LIGHT_MARKS && second === DEFAULT_SECOND_MARK;

	const save = async (patch: Partial<Calibration>, target = template?.id) => {
		if (!target || lockedNow.current || busy.current) return;
		busy.current = true;
		onBusyChange(true);
		window.clearTimeout(savedTimer.current);
		setPreview({ id: target, dx: 0, dy: 0, lightMarks: light, secondMark: second, ...patch });
		setSaveState("saving");
		try {
			const saved = await saveCalibration(target, { dx: 0, dy: 0, ...patch });
			onTemplateChanged(saved.template);
			setPreview(null);
			setSaveState("saved");
			savedTimer.current = window.setTimeout(() => setSaveState("idle"), 2000);
			if (saved.copied) {
				toast("success", 'Saved as "' + saved.template.name + '"',
					"Built-in templates stay unchanged, so your change was saved as your own copy.");
			}
			return saved.template;
		} catch (error) {
			setPreview(null);
			setSaveState("idle");
			toast("error", "The setting could not be saved", errorMessage(error));
		} finally {
			busy.current = false;
			onBusyChange(false);
		}
	};

	const defaults = async () => {
		if (disabled || isDefault) return;
		const previous = { lightMarks: light, secondMark: second };
		const patch: Partial<Calibration> = {};
		if (light !== DEFAULT_LIGHT_MARKS) patch.lightMarks = DEFAULT_LIGHT_MARKS;
		if (second !== DEFAULT_SECOND_MARK) patch.secondMark = DEFAULT_SECOND_MARK;
		const saved = await save(patch);
		if (saved) {
			toast("success", "Defaults restored", undefined, {
				label: "Undo", onClick: () => void save(previous, saved.id),
			});
		}
	};

	return (
		<ReadingSettings
			light={light} second={second} disabled={disabled} disabledReason={reason}
			onLightChange={(value) => void save({ lightMarks: value })}
			onSecondChange={(value) => void save({ secondMark: value })}
			actions={<div className="row wrap gap-2 reading-status">
					<span className="xsmall muted" role="status" aria-live="polite">
						{saveState === "saving" ? "Saving..." : saveState === "saved" ? "Saved" : "Saved with this template"}
					</span>
					<DefaultsButton
						onClick={() => void defaults()} isDefault={isDefault} disabled={disabled}
						disabledReason={reason} what="the reading settings"
					/>
				</div>}
		>
			{template?.builtin && <p className="xsmall muted">Built-in template: a change is saved as your own copy.</p>}
		</ReadingSettings>
	);
}

/** The batch the scans folder makes: its name after its bundles, or why it cannot be named (SilverZone). */
function BatchLine({ plan, input, resultCount }: { plan: BatchPlan | null; input?: string | null; resultCount?: boolean }) {
	if (!plan) return <p className="small muted">Checking the bundle folders…</p>;
	if (plan.problem || !plan.name) return <Notice tone="warning" title="This folder cannot be processed yet">{plan.problem ?? "The batch could not be named after its bundles."}</Notice>;
	const bundles = plan.bundles.length;
	return (
		<p className="small batch-line">
			<span className="muted">Batch name </span>
			<strong>{plan.name}</strong>
			<span className="muted">
				{" "}· {plural(bundles, "bundle")}
				{/* An agent that names the result files with the batch's total (E2_1928, ADR-057) says so once counted. */}
				{input ? <SheetCountText input={input} known={plan.sheets} named={resultCount ? plan.name : null} /> : `, ${plural(plan.sheets ?? 0, "sheet")}`}
				{plan.existing?.exists ? " · already in the output folder: CRATOR asks before replacing it" : ""}
			</span>
		</p>
	);
}

/** The JPG copies of the scans in the output folder's Compressed Files folder (SilverZone, 11 November 2026). */
function CopiesPanel({ compress, reading, sessionId, onStop }: { compress: CompressStatus; reading: boolean; sessionId: string | null; onStop: () => void }) {
	const { toast } = useApp();
	const active = ACTIVE.has(compress.state);
	const done = compress.progress?.processed ?? 0;
	const total = compress.progress?.total ?? 0;
	const workers = compress.workers ?? null;
	const folder = compress.outputPath ? baseName(compress.outputPath) : "Compressed Files";
	const open = () => {
		if (!sessionId) return;
		void openOutput(sessionId, compress.outputPath ?? null).catch((error) => toast("error", "Could not open the folder", errorMessage(error)));
	};
	return (
		<Panel
			title={<span className="row"><FileImage size={18} /> JPG copies</span>}
			subtitle={active ? (compress.state === "stopping" ? "Stopping" : reading ? "Made while the sheets are read" : "Being made") : folder}
			actions={active ? (
				<Button size="sm" variant="ghost" icon={<Stop size={14} weight="fill" />} onClick={onStop} disabled={compress.state === "stopping"}>
					Stop
				</Button>
			) : undefined}
		>
			<div className="col gap-3">
				<ProgressBar value={done} max={Math.max(1, total)} indeterminate={!total && active} label="JPG copies progress" tone={compress.state === "done" ? "success" : undefined} />
				{active && (
					<p className="small secondary-text">
						{total ? `${formatNumber(done)} of ${plural(total, "image")}` : "Finding the TIFF and JPEG scans…"}
						{workers ? ` · ${workers} at a time` : ""}
					</p>
				)}
				{compress.state === "done" && total === 0 && <Notice tone="warning">No TIFF or JPEG scans were found in that folder, so no JPG copies were made.</Notice>}
				{compress.state === "done" && total > 0 && (
					<Notice tone="success" action={<Button size="sm" icon={<FolderOpen size={14} />} onClick={open}>Open</Button>}>
						{plural(total, "JPG copy", "JPG copies")} in {folder}, one folder per bundle.
					</Notice>
				)}
				{compress.state === "stopped" && (
					<Notice tone="info">
						Stopped: {formatNumber(done)} of {plural(total, "image")} were copied. The scans are not changed.
					</Notice>
				)}
				{compress.errors?.length ? <Notice tone="error">{compress.errors[compress.errors.length - 1]}</Notice> : null}
			</div>
		</Panel>
	);
}

/** One line of the Ready checklist: done (tick) or still to do, with an optional Choose button. */
function ReadyItem({ done, label, value, title, problem, action }: { done: boolean; label: string; value: string; title?: string; problem?: boolean; action?: { label: string; onClick: () => void } }) {
	return (
		<li className={`ready-item ${done ? "done" : ""} ${problem ? "problem" : ""}`}>
			<span className="ready-icon" aria-hidden>
				{done ? <CheckCircle size={18} weight="fill" /> : problem ? <Warning size={18} weight="fill" /> : <Circle size={18} />}
			</span>
			<span className="col grow" style={{ gap: 0, minWidth: 0 }}>
				<span className="xsmall muted">
					{label}
					<span className="sr-only">{done ? " (done)" : " (to do)"}</span>
				</span>
				<span className={problem ? "small" : "small truncate"} title={title}>
					{value}
				</span>
			</span>
			{action && (
				<Button size="sm" variant="ghost" onClick={action.onClick}>
					{action.label}
				</Button>
			)}
		</li>
	);
}

/** " (AI and offline)" / " (AI)" / " (offline)": the readers this run uses, from its record. */
function handwritingReaders(record: HandwritingRecord | undefined): string {
	if (!record) return "";
	if (record.ai.length && record.offline.length) return " (AI and offline)";
	return record.ai.length ? " (AI)" : record.offline.length ? " (offline)" : "";
}

/** Before processing into a folder that holds results: what it holds, and the choice of a new folder beside it
 * (the default), replacing them, or cancelling (owner, 1 November 2026). */
function ReplaceResultsDialog({ ask, onAnswer }: { ask: { existing: FolderResults; folder: string; bundle?: boolean }; onAnswer: (choice: "new" | "replace" | null) => void }) {
	const { existing, folder, bundle } = ask;
	const name = baseName(folder) || folder;
	const from = existing.inputDir ? baseName(existing.inputDir) : "";
	const when = existing.created ? formatDate(existing.created) : "";
	const work = [
		existing.corrected ? `${formatNumber(existing.corrected)} corrected ${existing.corrected === 1 ? "sheet" : "sheets"}` : "",
		existing.verified ? `${formatNumber(existing.verified)} verified` : "",
		existing.graded ? "grading settings" : "",
	].filter(Boolean);
	const suggestion = existing.suggestionName ?? (existing.suggestion ? baseName(existing.suggestion) : null);
	if (bundle) {
		// SilverZone: the same bundles processed again (owner, 11 November 2026: ask each time).
		return (
			<Dialog
				open
				onClose={() => onAnswer(null)}
				title="This batch is already in the output folder"
				footer={
					<>
						<Button onClick={() => onAnswer(null)}>Cancel</Button>
						<Button variant="danger" onClick={() => onAnswer("replace")}>
							Replace it
						</Button>
						{suggestion && (
							<Button variant="primary" onClick={() => onAnswer("new")} data-autofocus>
								Keep both: save as “{suggestion}”
							</Button>
						)}
					</>
				}
			>
				<div className="col gap-3">
					{existing.filesOnly ? (
						<p>“{name}” already has result files in the output folder’s CSV, Excel or Access folder.</p>
					) : (
						<p>
							“{name}” holds the results of {plural(existing.sheets ?? 0, "sheet")}
							{from ? <> from the scans folder “{from}”</> : null}
							{when ? <>, processed {when}</> : null}
							{existing.templateName ? <> with “{existing.templateName}”</> : null}.
							{work.length ? <> They include {work.join(", ")}.</> : null}
						</p>
					)}
					<p className="secondary-text">
						Replacing it writes this batch’s results over its CSV, Excel and Access files
						{existing.filesOnly ? "." : "; the earlier results are kept as a backup only until the next run."}
						{suggestion ? <> To keep both, save this batch as “{suggestion}”.</> : null}
					</p>
				</div>
			</Dialog>
		);
	}
	return (
		<Dialog
			open
			onClose={() => onAnswer(null)}
			title="This folder already has results"
			footer={
				<>
					<Button onClick={() => onAnswer(null)}>Cancel</Button>
					<Button variant="danger" onClick={() => onAnswer("replace")}>
						Replace them
					</Button>
					{suggestion && (
						<Button variant="primary" onClick={() => onAnswer("new")} data-autofocus>
							Save to “{suggestion}”
						</Button>
					)}
				</>
			}
		>
			<div className="col gap-3">
				<p>
					“{name}” holds the results of {plural(existing.sheets ?? 0, "sheet")}
					{from ? <> from the scans folder “{from}”</> : null}
					{when ? <>, processed {when}</> : null}
					{existing.templateName ? <> with “{existing.templateName}”</> : null}.
					{work.length ? <> They include {work.join(", ")}.</> : null}
				</p>
				<p className="secondary-text">
					Processing into it replaces those results and their files; they are kept as a backup only until the next run.
					{suggestion ? <> To keep both, save this batch to a new folder beside it, “{suggestion}”.</> : <> To keep both, choose another folder.</>}
				</p>
			</div>
		</Dialog>
	);
}

/** Every sheet is read and the reading waits for another writer of the result files: Stop now throws it away. */
function StopReadDialog({ onKeep, onStop }: { onKeep: () => void; onStop: () => void }) {
	return (
		<Dialog
			open
			onClose={onKeep}
			title="Every sheet is read"
			footer={
				<>
					<Button variant="danger" onClick={onStop}>
						Stop and throw this reading away
					</Button>
					<Button variant="primary" onClick={onKeep} data-autofocus>
						Keep waiting
					</Button>
				</>
			}
		>
			<div className="col gap-3">
				<p>The result files of this batch are being written by Save result files. This reading is put in place as soon as that is done.</p>
				<p className="secondary-text">Stop now throws this reading away: every sheet would have to be read again.</p>
			</div>
		</Dialog>
	);
}

function RunPanel({ status, running, rate, startedAt, sessionId, onStopHandwriting, idle }: { status: Status | null; running: boolean; rate: number | null; startedAt: number | null; sessionId: string | null; onStopHandwriting: () => void; idle: ReactNode }) {
	const { toast } = useApp();
	const [now, setNow] = useState(Date.now());
	useEffect(() => {
		if (!running) return;
		const timer = window.setInterval(() => setNow(Date.now()), 1000);
		return () => window.clearInterval(timer);
	}, [running]);

	if (!status || status.state === "idle") {
		return (
			<Panel title="Ready" subtitle="Nothing is running">
				{idle}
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
			<Panel title={runPanelTitle(status, finishing)} subtitle={status.templateName}>
				<div className="col gap-4">
					{status.omrState === "preparing" ? (
						<p className="run-figure">{progress?.message || "Finding sheets"}</p>
					) : (
						<div className="run-figure">
							<span className="num">{formatNumber(processed)}</span>
							<span className="muted">of {plural(total, "sheet")}</span>
						</div>
					)}
					<ProgressBar value={processed} max={Math.max(1, total)} indeterminate={!total} label="OMR progress" />
					<div className="grid-3">
						<Stat value={rate && status.state !== "finalizing" ? formatNumber(rate) : "-"} label="Sheets / min" tone="accent" />
						<Stat value={finishing ? "-" : formatDuration(eta)} label="Time left" />
						<Stat value={formatDuration(elapsed)} label="Elapsed" />
					</div>
					{progress?.message && status.omrState !== "preparing" && <p className="small muted">{progress.message}</p>}
					{status.state === "finalizing" && <FinishSteps step={progress?.finish} />}
					{status.mode === "combined" && contact && (
						<div className="col gap-2 handwriting-progress">
							<div className="row between">
								<span className="small">Handwriting{handwritingReaders(status.handwriting)}</span>
								<span className="small num muted">
									{formatNumber(contact.processed)} / {formatNumber(contact.total || total)}
									{contact.failed ? ` · ${contact.failed} failed` : ""}
								</span>
							</div>
							<ProgressBar value={contact.processed} max={Math.max(1, contact.total || total)} thin label="Handwriting progress" />
							{contact.device && <p className="small muted">{contact.device}</p>}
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
	if (status.state === "done" && !counts) {
		// Finished, but its record could not be read just now (for example a program held run.json):
		// not "Stopped with an error" (inspection W6).
		return (
			<Panel title={<span className="row"><CheckCircle size={20} weight="fill" color="var(--success)" /> Finished</span>} subtitle={status.templateName}>
				<div className="col gap-3">
					<p className="small muted">Processing finished. The sheet counts could not be read here; open the results to see them.</p>
					{runDir && (
						<Button variant="primary" icon={<ListChecks size={15} />} onClick={() => navigate("results", { dir: runDir })} block>
							Browse results
							<ArrowRight size={14} />
						</Button>
					)}
				</div>
			</Panel>
		);
	}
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
						{plural(counts.total, "sheet")} in {status.seconds !== undefined && status.seconds < 1 ? "under a second" : formatDuration(status.seconds)} at about {formatNumber(status.rate ?? 0)} sheets per minute
						{status.workers ? (
							<span style={{ whiteSpace: "nowrap" }}>
								{" "}
								{/* Some processes read with one thread more when the workers do not divide evenly. */}
								{status.workers.threads !== undefined && status.workers.threads !== status.workers.processes * status.workers.threadsPerProcess
									? `(${status.workers.threads} workers in ${status.workers.processes} processes)`
									: `(${status.workers.processes} × ${status.workers.threadsPerProcess} workers)`}
							</span>
						) : (
							""
						)}
						.
					</p>
					{status.turned ? <p className="small muted">{plural(status.turned, "sheet")} scanned upside down: read and shown upright.</p> : null}
					{status.warnings?.map((warning) => (
						<Notice key={warning} tone="warning">
							{warning}
						</Notice>
					))}
					{status.aiUnsure && (
						<Notice tone="info">
							{status.aiUnsure.started ? "The unsure handwriting is being read with AI now; Results shows its progress." : `Nothing was sent to AI: ${status.aiUnsure.reason ?? "the reading could not start."}`}
						</Notice>
					)}
					{status.aiBatch && (
						<Notice tone={status.aiBatch.started ? "info" : "warning"}>
							{status.aiBatch.started
								? "Sent to AI in a Google batch, at half price. CRATOR asks Google every 30 seconds while it reads; Results shows how far it is, and the result files are written when the answers are in."
								: `Nothing was sent to Google: ${status.aiBatch.reason ?? "the batch could not start."} The result files were written with the offline readings.`}
						</Notice>
					)}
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
								<Button size="sm" variant="ghost" icon={<FolderOpen size={14} />} onClick={() => void openRunPath(runDir, "folder").catch((error) => toast("error", "Could not open the folder", errorMessage(error)))}>
									Open folder
								</Button>
							)}
							{runDir && status.outputs?.some((item) => item.type === "xlsx") && (
								<Button size="sm" variant="ghost" icon={<FileXls size={14} />} onClick={() => void openRunPath(runDir, "xlsx").catch((error) => toast("error", "Could not open the file", errorMessage(error)))}>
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
