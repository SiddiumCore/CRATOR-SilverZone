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
import { FALLBACK_WORKERS, PROCESSING_DEFAULTS, sameValue, useRestoreDefaults, workerCount } from "../components/defaults";
import { GuideLink } from "../guide/GuideLink";
import { KeepEndName } from "../components/KeepEndName";
import { TemplateCard, TemplateFactChips, TemplateLightbox, TemplatePickerDialog } from "../components/TemplateGallery";
import { TestDialog } from "../components/TestDialog";
import { DEFAULT_LIGHT_MARKS, lightMarksLevel } from "../components/LightMarks";
import { DEFAULT_SECOND_MARK, secondMark } from "../components/SecondMark";
import { ReadingSettings } from "../components/ReadingSettings";
import { FormLookNotice, useFormLook } from "../components/FormLook";
import { SheetCountText, stopThrowsReadingAway } from "../components/RunSteps";
import { boxesHold, plural, runPlan, sheetCount } from "../lib/handwriting";
import { HandwritingChoice } from "../components/ChoiceList";
import { RunPanel } from "../components/RunPanel";
import { batchProgress } from "../lib/aiBatch";
import { sayFolderWindowOpen } from "../lib/folderWindow";
import { formLookWords } from "../lib/formLook";
import { navigate, type Route } from "../lib/router";
import { formatDate, formatDuration, formatNumber, useApp, usePolling } from "../lib/store";
import { availableTemplateId } from "../lib/templateSelection";
import { BubbleCheck, Button, DefaultsButton, Dialog, EmptyState, Field, Notice, Panel, PathPicker, Segmented } from "../ui";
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

/** The run this screen started or picked up, kept while the app is open: coming back to Process shows it to its end
 * (the clock runs until Google's answers are in; ADR-067). */
let lastRun: { sessionId: string; clickedAt: number | null; expect: { copies: boolean; moves: boolean; ai: boolean; reading: boolean } } | null = null;

/** The current time, updated each minute while `active` (for the dated folder name shown before a run). */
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
	// When Start was pressed (seconds) and what the run was started with: the run panel's clock and rows (ADR-067).
	const [clickedAt, setClickedAt] = useState<number | null>(null);
	const [expect, setExpect] = useState({ copies: false, moves: false, ai: false, reading: true });
	// SilverZone (owner, 11 November 2026): the batch the scans folder makes in the output folder, named after its
	// bundles (agents with "bundleLayout"), and the JPG copies of the scans in its Compressed Files folder.
	const [plan, setPlan] = useState<ScanPlan | null>(null);
	const [planTick, setPlanTick] = useState(0);
	const [compress, setCompress] = useState<CompressStatus | null>(null);
	const [compressWatch, setCompressWatch] = useState(false);

	const template = templates.find((item) => item.id === prefs.templateId) ?? null;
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
					// The clock keeps counting from the real start after leaving and coming back (the agent's times).
					setClickedAt(active.startedAt ?? (lastRun?.sessionId === active.sessionId ? lastRun.clickedAt : null));
					if (lastRun?.sessionId === active.sessionId) setExpect(lastRun.expect);
					setStatus({ state: "running" });
				} else if (lastRun) {
					// A run of this app that ended meanwhile: shown to its end (the Google batch, the scans moved).
					const last = lastRun;
					setSessionId(last.sessionId);
					setClickedAt(last.clickedAt);
					setExpect(last.expect);
					// Only while something of it goes on, or for half an hour after it ended (then the Ready list again).
					getStatus(last.sessionId)
						.then((next) => {
							const ended = next.times?.end;
							const recent = !ended || Date.now() / 1000 - ended < 1800 || Boolean(next.aiBatch?.started && Date.now() / 1000 - ended < 86400);
							setStatus(next.state === "idle" || !recent ? null : next);
						})
						.catch(() => void 0);
				}
				// JPG copies still being made (with a batch, or alone): the same session; shown again.
				const copying = response.sessions.find((item) => ACTIVE.has(item.compressState ?? ""));
				if (copying && (!active || active.sessionId === copying.sessionId)) {
					setSessionId(copying.sessionId);
					setCompressWatch(true);
				} else if (lastRun && !active && lastRun.expect.copies) {
					getCompressionStatus(lastRun.sessionId, false).then((next) => setCompress(next.state === "idle" ? null : next)).catch(() => void 0);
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

	// The run the handwriting choice makes (ADR-067): the request's fields and the worker split come from this one plan,
	// so the screen never asks for the workers of a reading with AI while the run reads on this computer (owner's mode on
	// 6-12 processors). An agent's features not known yet: the current contract.
	const features = {
		known: Boolean(capabilities),
		handwritingEngine: Boolean(capabilities?.features?.includes("handwritingEngine")),
		handwritingTemplate: Boolean(capabilities?.features?.includes("handwritingTemplate")),
		aiBatch: Boolean(capabilities?.features?.includes("aiBatch")),
	};
	const hwPlan = runPlan(template, prefs.handwritingMode, prefs.aiWhen, ai.configured, features);
	const hasHandwriting = hwPlan.offer.zones > 0;
	const checksOnly = hwPlan.checksOnly;  // ADR-070: no handwriting box, a correction window checked with AI
	// The recommended worker count leaves room for the handwriting readers this run starts (agent/cpu_budget.py).
	const readsAi = hwPlan.budget.gemini;
	const readsOffline = hwPlan.budget.offline;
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
	// Save JPG copies in (ADR-067): the folder chosen, checked by the agent's one rule with the plan; none: Compressed Files.
	const copiesAsked = compressJpg && prefs.copiesDir ? prefs.copiesDir : null;
	useEffect(() => {
		if (!bundleLayout || !prefs.inputDir) {
			setPlan(null);
			return;
		}
		let cancelled = false;
		const input = prefs.inputDir;
		const timer = window.setTimeout(() => {
			planScans(input, outputDir, movesAsked, copiesAsked)
				.then((next) => !cancelled && setPlan(next))
				.catch(() => !cancelled && setPlan(null));
		}, 150);
		return () => {
			cancelled = true;
			window.clearTimeout(timer);
		};
	}, [bundleLayout, prefs.inputDir, outputDir, planTick, movesAsked.on, prefs.processedDir, prefs.errorDir, copiesAsked]); // eslint-disable-line react-hooks/exhaustive-deps
	// Before a run: do the first scans look like the chosen template (owner, 22 December 2026)? Only a warning: Start never
	// waits for it. Asked again when the folder, the template (or its file), or what is in the folder may have changed.
	const looks = Boolean(capabilities?.features?.includes("formLook")) && readSheets && !busy && !starting
		&& Boolean(template && !template.problem);
	const lookVersion = `${template?.revision ?? ""} ${template?.pictureRevision ?? ""} ${planTick}`;
	const [formLook, lookAgain] = useFormLook(looks ? prefs.inputDir : null, template?.id ?? null, lookVersion);
	const named = formLook?.named?.filter((item) => templates.some((other) => other.id === item.id && !other.problem));
	const otherForm = template && formLook ? formLookWords({ ...formLook, named }, template.name) : null;
	// An older agent ignores "New dated folder for each run" (then results are replaced as before) and the handwriting choice.
	const datedAvailable = Boolean(capabilities?.features?.includes("newFolderPerRun"));
	const agentLabels = Boolean(capabilities?.features?.includes("runLabel"));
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

	// "Use defaults" for the Output panel: the result files and the handwriting choice (Processing performance and When AI
	// checks the handwriting are in Settings, with their own Use defaults; ADR-067).
	const restoreDefaults = useRestoreDefaults();
	const handwritingIsDefault = !(hasHandwriting || checksOnly) || prefs.handwritingMode === PROCESSING_DEFAULTS.handwritingMode;
	const outputIsDefault = sameValue(prefs.formats, PROCESSING_DEFAULTS.formats) && handwritingIsDefault;
	const restoreOutputDefaults = () => {
		const previous = { formats: prefs.formats, handwritingMode: prefs.handwritingMode };
		restoreDefaults(
			() => setPrefs({ formats: [...PROCESSING_DEFAULTS.formats], handwritingMode: PROCESSING_DEFAULTS.handwritingMode }),
			() => setPrefs(previous),
		);
	};

	usePolling(
		async () => {
			if (!sessionId) return;
			try {
				const next = await getStatus(sessionId);
				setStatus(next);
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

	const chooseTemplate = (id: string) => {
		setPrefs({ templateId: id });
		lookAgain();
	};

	const chooseFolder = async (kind: "input" | "output") => {
		try {
			const picked = await pickFolder(kind === "input" ? "Choose the folder with scanned sheets" : "Choose where results are saved");
			if (kind === "input") {
				setPrefs({ inputDir: picked.path });
				lookAgain();
			} else setPrefs({ outputDir: picked.path });
		} catch (error) {
			if (sayFolderWindowOpen(error, toast)) return;
			const message = errorMessage(error);
			if (!message.includes("No folder")) toast("error", "Folder picker failed", message);
		}
	};

	/** Save JPG copies in (ADR-067): a folder chosen in the folder window, remembered on this computer. */
	const chooseCopiesFolder = async () => {
		try {
			const picked = await pickFolder("Choose where the JPG copies are saved");
			setPrefs({ copiesDir: picked.path });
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
		// The handwriting fields of the run's plan (ADR-067): the same request as the earlier screens for the same choice.
		...hwPlan.request,
		infoThreads: prefs.infoThreads,
		...(agentLabels && runLabel.trim() ? { runLabel: runLabel.trim() } : {}),
		handwritingDevice: prefs.handwritingCard,
	});

	/**
	 * SilverZone: the batch is named after its bundles (checked again now: the folder may have changed), saved in the
	 * output folder's CSV, Excel and Access folders; a batch already there is replaced or saved as a copy, as chosen.
	 * JPG copies go to Compressed Files with the reading, or alone (Read the sheets off).
	 */
	const startBundles = async (input: string, root: string) => {
		const fresh = await planScans(input, root, movesAsked, copiesAsked);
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
		if (fresh.copiesProblem && compressJpg) {
			setStartError(fresh.copiesProblem);
			return;
		}
		if (!readSheets) {
			const id = sessionId ?? (await createSession());
			setSessionId(id);
			markStart(id, { copies: true, moves: false, ai: false, reading: false });
			setStatus(null);
			setCompress(await startCompression(id, { inputDirPath: input, outputDirPath: root, bundleLayout: true, copiesDir: copiesAsked }));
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
		markStart(id, { copies: compressJpg, moves: Boolean(moveScans), ai: hwPlan.request.aiAfter === "batch", reading: true });
		setCompress(null);
		const started = await startRun(id, {
			...runOptions(), outputDirPath: root, bundleLayout: true, batchName, compressJpg, copiesDir: copiesAsked,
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

	/** Start pressed: the clock starts now, and the run is kept to show it to its end when coming back (ADR-067). */
	const markStart = (id: string, expected: typeof expect) => {
		const now = Date.now() / 1000;
		setClickedAt(now);
		setExpect(expected);
		lastRun = { sessionId: id, clickedAt: now, expect: expected };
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
				markStart(id, { copies: false, moves: false, ai: hwPlan.request.aiAfter === "batch", reading: true });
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

	// The output folder is one of CRATOR's own folders (a highlighted .crator.prev in the folder window, the CSV folder ...).
	const outputProblem = bundleLayout && prefs.inputDir ? plan?.outputProblem ?? null : null;
	// The scans of the last batch are still being moved out, or the chosen folders cannot take them.
	const movesBlock = Boolean(plan?.scansBusy || (movesAsked.on && !plan?.movesOff && plan?.moveProblem));
	const copiesProblem = bundleLayout && compressJpg && prefs.inputDir ? plan?.copiesProblem ?? null : null;
	const canStart = bundleLayout
		? Boolean(prefs.inputDir && outputDir && !busy && !savingReading && !outputProblem && !movesBlock && !copiesProblem && (!readSheets || (template && !template.problem && plan?.name)))
		: Boolean(template && prefs.inputDir && outputDir && !running && !savingReading && !template.problem);
	const templateChanged = (saved: TemplateSummary) => {
		setTemplates((current) => [...current.filter((item) => item.id !== saved.id), saved]);
		setPrefs({ templateId: saved.id });
	};
	const outputName = bundleLayout
		? readSheets ? plan?.name ?? (plan?.problem ? "not ready" : "…") : "Compressed Files"
		: dated ? datedName : baseName(outputDir);

	// Windows refuses long paths mid-run: the agent checks the results folder (with the dated
	// folder when there is one) against 180 characters; the checklist says it before Start.
	const finalOutput = bundleLayout
		? outputDir && readSheets && plan?.name ? joinPath(outputDir, "Batches", plan.name) : outputDir
		: dated && outputDir && datedName ? joinPath(outputDir, datedName) : outputDir;
	// The batch a scans folder makes cannot be named (a folder that is not a bundle, sheets outside the bundle folders).
	const planProblem = bundleLayout && readSheets && prefs.inputDir ? plan?.problem ?? null : null;
	const pathOverBy = platform === "windows" && finalOutput ? finalOutput.length - 180 : 0;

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
								? "Choose a template and a folder of scanned bundles, then Start. CRATOR writes CSV, Excel and Access files named after the bundles."
								: "Choose a template and a folder of scanned sheets, then Start. CRATOR writes CSV and Excel files you can review and grade."}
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
							{otherForm && (
								<FormLookNotice
									words={otherForm}
									onUse={(id, name) => {
										chooseTemplate(id);
										toast("success", "Template selected for processing", name);
									}}
								/>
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
									<Field label="What to do">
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
								{canCompress && compressJpg && (
									<Field label="Save JPG copies in" help="One folder per bundle. The scans themselves are not changed.">
										<PathPicker
											value={prefs.copiesDir}
											placeholder="Compressed Files in the output folder (default)"
											onPick={() => void chooseCopiesFolder()}
											onClear={prefs.copiesDir ? () => setPrefs({ copiesDir: null }) : undefined}
											disabled={busy}
										/>
										{copiesProblem && (
											<Notice tone="warning" title="Choose another folder for the JPG copies">
												{copiesProblem}
											</Notice>
										)}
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
									<Field label="Name (optional)" htmlFor="run-label" help="Shown on Results, to tell your batches apart.">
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
											? `${readSheets ? "The CSV, Excel, Access and Batches folders are made here." : "The JPG copies go to its Compressed Files folder, unless you choose another folder above."}${prefs.outputDir ? "" : " Default: Downloads › CRATOR Results."}`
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
								<Field label="Result files">
									<div className="row wrap gap-6">
										<BubbleCheck square checked label="CSV" onChange={() => void 0} disabled />
										<BubbleCheck square checked={prefs.formats.includes("xlsx")} label="Excel (.xlsx)" onChange={(on) => toggleFormat("xlsx", on)} disabled={busy} />
										<BubbleCheck square checked={prefs.formats.includes("accdb")} label="Access (.mdb)" onChange={(on) => toggleFormat("accdb", on)} disabled={busy} />
									</div>
								</Field>
								{(hasHandwriting || checksOnly) && (
									<Field label={checksOnly ? "Corrections" : "Handwriting"}>
										{prefs.handwritingNotice && (
											<Notice
												tone="info"
												title="Your handwriting setting changed"
												action={<Button size="sm" variant="ghost" onClick={() => setPrefs({ handwritingNotice: false })}>Got it</Button>}
											>
												“Unsure sheets now” is no longer offered here: the sheets now go to Google AI after the reading, at half price. Results still offers Read with AI.
											</Notice>
										)}
										<HandwritingChoice
											plan={hwPlan}
											value={prefs.handwritingMode}
											aiWhen={prefs.aiWhen}
											template={template}
											onChange={(handwritingMode) => setPrefs({ handwritingMode, handwritingNotice: false })}
											disabled={running}
											onAddKey={() => setKeyOpen(true)}
										/>
									</Field>
								)}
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
						{(compress || (status && status.state !== "idle")) && (
							<RunPanel
								status={status && status.state !== "idle" ? status : null}
								compress={compress}
								sessionId={sessionId}
								clickedAt={clickedAt}
								expect={expect}
								onStopHandwriting={stopHandwriting}
								onStopCopies={stopCopies}
							/>
						)}
						{!compress && (!status || status.state === "idle") && (
						<ReadyPanel
							idle={
								<ul className="ready-list" aria-label="Before you start">
									{readSheets && (
									<ReadyItem
										done={Boolean(template && !template.problem)}
										label="Template"
										value={template ? (template.problem ? `${template.name}: cannot be used` : otherForm ? otherForm.ready : template.name) : templatesLoaded ? "Not chosen" : "…"}
										problem={Boolean(template?.problem)}
										caution={Boolean(otherForm)}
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
									{canCompress && compressJpg && (
										<ReadyItem
											done={!copiesProblem}
											problem={Boolean(copiesProblem)}
											label="JPG copies"
											value={copiesProblem ? "Choose another folder: see Save JPG copies in." : prefs.copiesDir ? baseName(prefs.copiesDir) : "Compressed Files (default)"}
											title={prefs.copiesDir ?? plan?.compressDir ?? undefined}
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
						{/* When the scans have moved out, the scans folder is looked at again: its count, and Start (it waited for the move). The
						    run panel shows the move; this panel only what needs doing (scans left, a move cut short). */}
						{agentMoves && status?.state === "done" && status.runDir && <ScanMovesStatus dir={status.runDir} panel problemsOnly onSettled={() => setPlanTick((tick) => tick + 1)} />}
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
			<TemplatePickerDialog open={pickerOpen} onClose={() => setPickerOpen(false)} templates={templates} selectedId={prefs.templateId} onSelect={chooseTemplate} />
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
						if (chosen.id !== prefs.templateId) toast("success", "Template selected for processing", chosen.name);
						chooseTemplate(chosen.id);
					}}
				/>
			)}
			{testOpen && template && (
				<TestDialog
					open={testOpen}
					onClose={() => setTestOpen(false)}
					templateId={template.id}
					aiBoxes={hwPlan.offer.aiBoxes}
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
				description="With AI check needs an AI key on this computer. Until one is added, handwriting is read on this computer only."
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

/** One line of the Ready checklist: done (tick) or still to do, with an optional Choose button. `caution`: done, but worth a
 * look before starting. */
function ReadyItem({ done, label, value, title, problem, caution, action }: {
	done: boolean; label: string; value: string; title?: string; problem?: boolean; caution?: boolean;
	action?: { label: string; onClick: () => void };
}) {
	const Icon = caution || (problem && !done) ? Warning : done ? CheckCircle : Circle;
	return (
		<li className={`ready-item ${caution ? "caution" : done ? "done" : ""} ${problem ? "problem" : ""}`}>
			<span className="ready-icon" aria-hidden>
				<Icon size={18} weight={Icon === Circle ? undefined : "fill"} />
			</span>
			<span className="col grow" style={{ gap: 0, minWidth: 0 }}>
				<span className="xsmall muted">
					{label}
					<span className="sr-only">{caution ? " (check)" : done ? " (done)" : " (to do)"}</span>
				</span>
				<span className={problem || caution ? "small" : "small truncate"} title={title}>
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

/** Before a run: what it needs (the Ready checklist). A run is shown by components/RunPanel.tsx (ADR-067). */
function ReadyPanel({ idle }: { idle: ReactNode }) {
	return (
		<Panel title="Ready" subtitle="Nothing is running">
			{idle}
		</Panel>
	);
}
