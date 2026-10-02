import { useEffect, useRef, useState } from "react";
import {
	createSession,
	startRun,
	getStatus,
	getRecentLogs,
	openOutput,
	pickOutputDir,
	getSystemPaths,
	getGeminiSettings,
	pickInputDir,
	loadTemplate,
	saveTemplate,
	openTemplatesFolder,
	previewTemplate,
	getActiveSessions,
	stopRun,
	stopContactRun,
	runFileMatch,
	startCompression,
	getCompressionStatus,
	stopCompression,
	saveGeminiApiKey,
	removeGeminiApiKey,
	type CompressStatus,
	type FileMatchResult,
	type GeminiSettings,
	type Status,
	type SystemCapabilities,
	type TemplateKind,
} from "../api/agent";
import {
	clearSharedRunSession,
	publishSharedRunSession,
	readSharedRunSession,
	sharedRunSessionHasActiveWork,
	subscribeSharedRunSession,
	type SharedRunSession,
	type SharedRunTab,
} from "../sessionSync";

type ActiveSession = Awaited<ReturnType<typeof getActiveSessions>>["sessions"][number];
type WorkflowStep = 1 | 2 | 3;
type CollapsibleWorkflowStep = 1 | 2;
const RECENT_LOG_LIMIT = 20;

function isOmrActive(state?: string | null) {
	return state === "running" || state === "queued" || state === "stopping" || state === "finalizing";
}

function isCompressionActive(state?: string | null) {
	return state === "queued" || state === "running" || state === "stopping";
}

export function Run() {
	const [initialSharedSession] = useState(() => readSharedRunSession());
	const tabIdRef = useRef(`crator-tab-${Date.now()}-${Math.random().toString(36).slice(2)}`);
	const lastSharedUpdateRef = useRef(initialSharedSession?.updatedAt ?? 0);
	const restoredSharedSessionRef = useRef(Boolean(initialSharedSession));
	const sessionIdRef = useRef<string | null>(initialSharedSession?.sessionId ?? null);
	const isRunningRef = useRef(initialSharedSession?.isRunning ?? false);
	const compressRunningRef = useRef(isCompressionActive(initialSharedSession?.compressState));
	const [sessionId, setSessionId] = useState<string | null>(() => initialSharedSession?.sessionId ?? null);
	const [setLayout, setSetLayout] = useState(false);
	const outputDirName = "CRATOR-Outputs";
	const [numThreads, setNumThreads] = useState(() => initialSharedSession?.numThreads ?? 4);
	const [extractContactInfo, setExtractContactInfo] = useState(() => initialSharedSession?.extractContactInfo ?? true);
	const [infoThreads, setInfoThreads] = useState(() => initialSharedSession?.infoThreads ?? 8);
	const [capabilities, setCapabilities] = useState<SystemCapabilities | null>(null);
	const [status, setStatus] = useState<Status | null>(null);
	const [logLines, setLogLines] = useState<string[]>([]);
	const [logsLoading, setLogsLoading] = useState(false);
	const [logsError, setLogsError] = useState<string | null>(null);
	const [isRunning, setIsRunning] = useState(() => initialSharedSession?.isRunning ?? false);
	const [isStarting, setIsStarting] = useState(false);
	const startSelectedRef = useRef(false);
	const [pickedOutputPath, setPickedOutputPath] = useState<string | null>(() => initialSharedSession?.pickedOutputPath ?? null);
	const [pickedInputPath, setPickedInputPath] = useState<string | null>(() => initialSharedSession?.pickedInputPath ?? null);
	const [compressInputPath, setCompressInputPath] = useState<string | null>(() => initialSharedSession?.compressInputPath ?? null);
	const [fileMatchInputPath, setFileMatchInputPath] = useState<string | null>(() => initialSharedSession?.fileMatchInputPath ?? null);
	const [lastRunOutputPath, setLastRunOutputPath] = useState<string | null>(() => initialSharedSession?.lastRunOutputPath ?? null);
	const [showEditor, setShowEditor] = useState(false);
	const [templateText, setTemplateText] = useState("");
	const [templatePath, setTemplatePath] = useState("");
	const [templateError, setTemplateError] = useState<string | null>(null);
	const [templateNotice, setTemplateNotice] = useState<string | null>(null);
	const [editingTemplate, setEditingTemplate] = useState<TemplateKind>("main");
	const [previewImage, setPreviewImage] = useState("");
	const [previewPath, setPreviewPath] = useState("");
	const [previewError, setPreviewError] = useState<string | null>(null);
	const [previewWarning, setPreviewWarning] = useState<string | null>(null);
	const [previewLoading, setPreviewLoading] = useState(false);
	const [showAdvanced, setShowAdvanced] = useState(false);
	const [showLogs, setShowLogs] = useState(false);
	const [activeWorkflowStep, setActiveWorkflowStep] = useState<WorkflowStep>(() =>
		initialSharedSession && sharedRunSessionHasActiveWork(initialSharedSession) ? 3 : 1
	);
	const [expandedWorkflowSteps, setExpandedWorkflowSteps] = useState<Record<CollapsibleWorkflowStep, boolean>>({
		1: true,
		2: true,
	});
	const [activeTab, setActiveTab] = useState<SharedRunTab>(() => initialSharedSession?.activeTab ?? "omr");
	const [runOmrEnabled, setRunOmrEnabled] = useState(() => initialSharedSession?.runOmrEnabled ?? true);
	const [runCompressEnabled, setRunCompressEnabled] = useState(() => initialSharedSession?.runCompressEnabled ?? true);
	const compressOutputDirName = "CRATOR-Compressed-JPG";
	const [pickedCompressOutputPath, setPickedCompressOutputPath] = useState<string | null>(() => initialSharedSession?.pickedCompressOutputPath ?? null);
	const [sharedCompressState, setSharedCompressState] = useState<string | null>(() => initialSharedSession?.compressState ?? null);
	const [compressStatus, setCompressStatus] = useState<CompressStatus | null>(null);
	const [fileMatchResult, setFileMatchResult] = useState<FileMatchResult | null>(null);
	const [fileMatchLoading, setFileMatchLoading] = useState(false);
	const [fileMatchError, setFileMatchError] = useState<string | null>(null);
	const [geminiSettings, setGeminiSettings] = useState<GeminiSettings | null>(null);
	const [geminiApiKey, setGeminiApiKey] = useState("");
	const [geminiSettingsBusy, setGeminiSettingsBusy] = useState(false);
	const [geminiSettingsMessage, setGeminiSettingsMessage] = useState<string | null>(null);
	const [geminiSettingsError, setGeminiSettingsError] = useState<string | null>(null);
	const previewRequestRef = useRef(0);
	const logRequestRef = useRef(0);
	const macGeminiDefaultAppliedRef = useRef(Boolean(initialSharedSession));
	const geminiSelectionTouchedRef = useRef(false);
	const currentCompressState = compressStatus?.state ?? sharedCompressState;
	const compressRunning = isCompressionActive(currentCompressState);
	const workWasRunningRef = useRef(
		(initialSharedSession?.isRunning ?? false) ||
		isCompressionActive(initialSharedSession?.compressState)
	);

	function toggleWorkflowStep(step: CollapsibleWorkflowStep) {
		setExpandedWorkflowSteps((current) => ({
			...current,
			[step]: !current[step],
		}));
	}

	function updateWorkflowAfterFolderSelection(
		nextOmrInput: string | null = pickedInputPath,
		nextCompressInput: string | null = compressInputPath,
	) {
		const programCount = Number(runOmrEnabled) + Number(runCompressEnabled) + Number(extractContactInfo);
		const effectiveJpgInput = nextCompressInput || nextOmrInput;
		const inputsReady =
			(!(runOmrEnabled || extractContactInfo) || Boolean(nextOmrInput)) &&
			(!runCompressEnabled || Boolean(effectiveJpgInput));
		setActiveWorkflowStep(programCount > 0 && inputsReady ? 3 : 2);
	}

	function resetRestoredIdleState() {
		logRequestRef.current += 1;
		sessionIdRef.current = null;
		isRunningRef.current = false;
		compressRunningRef.current = false;
		setSessionId(null);
		setSetLayout(false);
		setNumThreads(4);
		setExtractContactInfo(true);
		setInfoThreads(8);
		setStatus(null);
		setLogLines([]);
		setLogsLoading(false);
		setLogsError(null);
		setShowLogs(false);
		setIsRunning(false);
		setPickedInputPath(null);
		setPickedOutputPath(null);
		setCompressInputPath(null);
		setPickedCompressOutputPath(null);
		setSharedCompressState(null);
		setCompressStatus(null);
		setFileMatchInputPath(null);
		setFileMatchResult(null);
		setFileMatchError(null);
		setFileMatchLoading(false);
		setLastRunOutputPath(null);
		setActiveTab("omr");
		setRunOmrEnabled(true);
		setRunCompressEnabled(true);
		setActiveWorkflowStep(1);
	}

	function applySharedSession(session: SharedRunSession) {
		const currentHasActiveWork = isRunningRef.current || compressRunningRef.current;
		if (
			currentHasActiveWork &&
			!sharedRunSessionHasActiveWork(session) &&
			session.sessionId !== sessionIdRef.current
		) {
			return;
		}

		const sessionChanged = session.sessionId !== sessionIdRef.current;
		if (sessionChanged) {
			logRequestRef.current += 1;
			setStatus(null);
			setCompressStatus(null);
			setLogLines([]);
			setLogsLoading(false);
			setLogsError(null);
			setShowLogs(false);
		}

		setSessionId(session.sessionId);
		setActiveTab(session.activeTab);
		setIsRunning(session.isRunning);
		setPickedInputPath(session.pickedInputPath);
		setPickedOutputPath(session.pickedOutputPath);
		setCompressInputPath(session.compressInputPath);
		setPickedCompressOutputPath(session.pickedCompressOutputPath);
		setSharedCompressState(session.compressState);
		setFileMatchInputPath(session.fileMatchInputPath);
		setLastRunOutputPath(session.lastRunOutputPath);
		setRunOmrEnabled(session.runOmrEnabled);
		setRunCompressEnabled(session.runCompressEnabled);
		setExtractContactInfo(session.extractContactInfo);
		setNumThreads(session.numThreads);
		setInfoThreads(session.infoThreads);
		if (sharedRunSessionHasActiveWork(session)) {
			setActiveWorkflowStep(3);
		}
	}

	function applyActiveSession(active: ActiveSession) {
		restoredSharedSessionRef.current = false;
		const omrActive = isOmrActive(active.state) || isOmrActive(active.omrState) || isOmrActive(active.contactState);
		const compressionActive = isCompressionActive(active.compressState);
		const sessionChanged = active.sessionId !== sessionIdRef.current;
		setSharedCompressState(active.compressState ?? null);

		if (sessionChanged) {
			logRequestRef.current += 1;
			setStatus(null);
			setCompressStatus(null);
			setLogLines([]);
			setLogsLoading(false);
			setLogsError(null);
			setShowLogs(false);
		}

		setSessionId(active.sessionId);
		setIsRunning(omrActive);
		if (active.mode) {
			setRunOmrEnabled(active.mode !== "contact_only");
			setExtractContactInfo(active.mode === "contact_only" || active.mode === "combined");
		}
		if (active.numThreads) setNumThreads(active.numThreads);
		if (active.infoThreads) setInfoThreads(active.infoThreads);
		if (omrActive || compressionActive) {
			setActiveTab("omr");
			setActiveWorkflowStep(3);
		}
		if (active.omrInputPath) {
			setPickedInputPath(active.omrInputPath);
		} else if (active.inputPath && omrActive) {
			setPickedInputPath(active.inputPath);
		}
		if (active.outputPath) {
			setPickedOutputPath(active.outputPath);
			setLastRunOutputPath(active.outputPath);
		}
		if (compressionActive) {
			getCompressionStatus(active.sessionId)
				.then((current) => {
					setCompressStatus(current);
					setSharedCompressState(current.state);
					if (current.inputPath) setCompressInputPath(current.inputPath);
				})
				.catch(() => void 0);
		} else if (active.compressInputPath) {
			setCompressInputPath(active.compressInputPath);
		}
	}

	useEffect(() => {
		getSystemPaths(extractContactInfo, runCompressEnabled)
			.then((p) => {
				setCapabilities(p);
				setNumThreads((current) => Math.max(1, Math.min(p.max_omr_threads, current === 4 ? p.recommended_omr_threads : current)));
			})
			.catch(() => void 0);
	}, [extractContactInfo, runCompressEnabled]);

	useEffect(() => {
		let cancelled = false;
		getGeminiSettings()
			.then((settings) => {
				if (!cancelled) setGeminiSettings(settings);
			})
			.catch(() => {
				if (!cancelled) setGeminiSettings(null);
			});
		return () => { cancelled = true; };
	}, []);

	useEffect(() => {
		if (
			macGeminiDefaultAppliedRef.current ||
			geminiSelectionTouchedRef.current ||
			!capabilities ||
			!geminiSettings
		) return;
		macGeminiDefaultAppliedRef.current = true;
		if (capabilities.platform === "macos" && !geminiSettings.configured) {
			// A fresh Mac install intentionally contains no embedded credential.
			// Start with local OMR/JPG enabled; the user can opt in after saving a key.
			setExtractContactInfo(false);
		}
	}, [capabilities, geminiSettings]);

	useEffect(() => {
		sessionIdRef.current = sessionId;
	}, [sessionId]);

	useEffect(() => {
		isRunningRef.current = isRunning;
	}, [isRunning]);

	useEffect(() => {
		compressRunningRef.current = compressRunning;
	}, [compressRunning]);

	useEffect(() => {
		const workIsRunning = isRunning || compressRunning;
		if (!workWasRunningRef.current && workIsRunning) {
			setActiveWorkflowStep(3);
		} else if (workWasRunningRef.current && !workIsRunning) {
			setActiveWorkflowStep(1);
		}
		workWasRunningRef.current = workIsRunning;
	}, [isRunning, compressRunning]);

	useEffect(() => {
		return subscribeSharedRunSession(tabIdRef.current, (session) => {
			if (session.updatedAt <= lastSharedUpdateRef.current) return;
			lastSharedUpdateRef.current = session.updatedAt;
			applySharedSession(session);
		});
	}, []);

	useEffect(() => {
		const hasActiveWork = isRunning || compressRunning;
		if (!hasActiveWork) {
			if (lastSharedUpdateRef.current > 0) {
				clearSharedRunSession();
				lastSharedUpdateRef.current = 0;
			}
			return;
		}

		const session: SharedRunSession = {
			version: 1,
			updatedAt: Date.now(),
			sourceTabId: tabIdRef.current,
			sessionId,
			activeTab,
			isRunning,
			compressState: currentCompressState,
			pickedInputPath,
			pickedOutputPath,
			compressInputPath,
			pickedCompressOutputPath,
			fileMatchInputPath,
			lastRunOutputPath,
			runOmrEnabled,
			runCompressEnabled,
			extractContactInfo,
			numThreads,
			infoThreads,
		};
		lastSharedUpdateRef.current = session.updatedAt;
		publishSharedRunSession(session);
	}, [
		sessionId,
		activeTab,
		isRunning,
		compressRunning,
		currentCompressState,
		pickedInputPath,
		pickedOutputPath,
		compressInputPath,
		pickedCompressOutputPath,
		fileMatchInputPath,
		lastRunOutputPath,
		runOmrEnabled,
		runCompressEnabled,
		extractContactInfo,
		numThreads,
		infoThreads,
	]);

	useEffect(() => {
		let cancelled = false;
		let timer: number | undefined;

		const pollActiveSessions = async () => {
			try {
				const res = await getActiveSessions();
				if (cancelled) return;
				const active = res.sessions.find((candidate) => (
					isOmrActive(candidate.state) ||
					isOmrActive(candidate.omrState) ||
					isOmrActive(candidate.contactState) ||
					isCompressionActive(candidate.compressState)
				));
				if (active) {
					applyActiveSession(active);
				} else {
					clearSharedRunSession();
					if (restoredSharedSessionRef.current) {
						restoredSharedSessionRef.current = false;
						lastSharedUpdateRef.current = 0;
						resetRestoredIdleState();
					}
				}
			} catch {
				// The agent may still be starting; the App health check handles connection state.
			} finally {
				if (!cancelled) {
					timer = window.setTimeout(pollActiveSessions, 3000);
				}
			}
		};

		void pollActiveSessions();
		return () => {
			cancelled = true;
			if (timer !== undefined) window.clearTimeout(timer);
		};
	}, []);

	useEffect(() => {
		if (!sessionId || !isRunning) return;
		let cancelled = false;
		let pollTimer: number | undefined;

		const pollStatus = async () => {
			try {
				const s = await getStatus(sessionId);
				if (cancelled) return;
				setStatus(s);
				if (isOmrActive(s.state)) {
					pollTimer = window.setTimeout(pollStatus, 1000);
				} else {
					setIsRunning(false);
				}
			} catch {
				if (cancelled) return;
				setIsRunning(false);
			}
		};

		void pollStatus();
		return () => {
			cancelled = true;
			if (pollTimer !== undefined) window.clearTimeout(pollTimer);
		};
	}, [sessionId, isRunning]);

	useEffect(() => {
		if (!showEditor) return;
		const timer = window.setTimeout(() => {
			void refreshTemplatePreview(templateText);
		}, 500);
		return () => window.clearTimeout(timer);
	}, [showEditor, templateText, editingTemplate, pickedInputPath, capabilities?.platform]);

	useEffect(() => {
		if (!sessionId) return;
		let cancelled = false;

		const poll = async () => {
			try {
				const current = await getCompressionStatus(sessionId);
				if (cancelled) return;
				setCompressStatus(current);
				setSharedCompressState(current.state);
				if (isCompressionActive(current.state)) {
					window.setTimeout(poll, 1000);
				}
			} catch {
				if (!cancelled) {
					window.setTimeout(poll, 1500);
				}
			}
		};

		void poll();
		return () => {
			cancelled = true;
		};
	}, [sessionId, compressStatus?.state]);

	async function ensureSession() {
		if (!sessionId) {
			const id = await createSession();
			setSessionId(id);
			return id;
		}
		return sessionId;
	}

	async function onSaveGeminiApiKey() {
		setGeminiSettingsBusy(true);
		setGeminiSettingsError(null);
		setGeminiSettingsMessage(null);
		try {
			const settings = await saveGeminiApiKey(geminiApiKey.trim());
			setGeminiSettings(settings);
			setGeminiApiKey("");
			setGeminiSettingsMessage("Gemini API key saved securely.");
		} catch (error: any) {
			setGeminiSettingsError(error?.message || "Could not save the Gemini API key.");
		} finally {
			setGeminiSettingsBusy(false);
		}
	}

	async function onRemoveGeminiApiKey() {
		if (!window.confirm("Remove the securely stored Gemini API key from this computer?")) return;
		setGeminiSettingsBusy(true);
		setGeminiSettingsError(null);
		setGeminiSettingsMessage(null);
		try {
			const settings = await removeGeminiApiKey();
			setGeminiSettings(settings);
			setGeminiApiKey("");
			setGeminiSettingsMessage(
				settings.configured
					? "The stored key was removed; another configured key source is still active."
					: "Gemini API key removed."
			);
		} catch (error: any) {
			setGeminiSettingsError(error?.message || "Could not remove the Gemini API key.");
		} finally {
			setGeminiSettingsBusy(false);
		}
	}

	async function onRun(sessionOverride?: string, propagateError = false) {
		if (!pickedInputPath) {
			alert("Please pick an input folder first.");
			return;
		}
		setStatus(null); // Clear previous status
		logRequestRef.current += 1;
		setLogLines([]);
		setLogsLoading(false);
		setLogsError(null);
		setShowLogs(false);
		const id = sessionOverride || await ensureSession();
		// Store the actual output path that will be used for this run
		const outputName = outputDirName.trim() || "CRATOR-Outputs";
		const actualOutputPath = pickedOutputPath || capabilities?.defaultOmrOutputPath || null;
		setLastRunOutputPath(actualOutputPath);
		const safeThreads = Math.max(1, Math.min(capabilities?.max_omr_threads ?? numThreads, numThreads || 4));
		const safeInfoThreads = Math.max(1, Math.min(16, infoThreads || 8));
		setNumThreads(safeThreads);
		setInfoThreads(safeInfoThreads);
		try {
			await startRun(id, {
				setLayout,
				inputDirPath: pickedInputPath || undefined,
				outputDirName: pickedOutputPath ? undefined : outputName,
				outputDirPath: pickedOutputPath || undefined,
				numThreads: safeThreads,
				extractContactInfo,
				contactInfoOnly: extractContactInfo && !runOmrEnabled,
				infoThreads: safeInfoThreads,
				reserveForJpg: runCompressEnabled,
			});
		} catch (e: any) {
			setIsRunning(false);
			if (propagateError) throw e;
			alert(e?.message || "Failed to start processing.");
			return;
		}
		setIsRunning(true);
	}

	async function onStartCompression(sessionOverride?: string, propagateError = false) {
		const compressionInput = compressInputPath || pickedInputPath;
		if (!compressionInput) {
			alert("Please pick a JPG input folder first.");
			return;
		}
		const id = sessionOverride || await ensureSession();
		const outputName = compressOutputDirName.trim() || "CRATOR-Compressed-JPG";
		try {
			const started = await startCompression(id, {
				inputDirPath: compressionInput,
				outputDirPath: pickedCompressOutputPath || undefined,
				outputDirName: pickedCompressOutputPath ? undefined : outputName,
			});
			setCompressStatus(started);
			setSharedCompressState(started.state);
		} catch (e: any) {
			if (propagateError) throw e;
			alert(e?.message || "Failed to start JPG compression.");
		}
	}

	async function onRunSelected() {
		if (startSelectedRef.current) return;
		if (!runOmrEnabled && !runCompressEnabled && !extractContactInfo) {
			alert("Select OMR, Gemini contact extraction, JPG compression, or a combination.");
			return;
		}
		if ((runOmrEnabled || extractContactInfo) && !pickedInputPath) {
			alert("Please pick a sheet-image input folder first.");
			return;
		}
		if (runCompressEnabled && !(compressInputPath || pickedInputPath)) {
			alert("Please pick a JPG input folder first.");
			return;
		}
		if (extractContactInfo && geminiSettings?.configured !== true) {
			setShowAdvanced(true);
			setGeminiSettingsError(
				capabilities?.platform === "macos"
					? "Save a Gemini API key before starting contact extraction."
					: "Add the Gemini API key to gemini_config.json and restart CRATOR."
			);
			return;
		}
		startSelectedRef.current = true;
		setIsStarting(true);
		try {
			setActiveWorkflowStep(3);
			const id = await ensureSession();
			const starts: Array<{ kind: "sheet" | "jpg"; promise: Promise<void> }> = [];
			if ((runOmrEnabled || extractContactInfo) && !isRunning) {
				starts.push({ kind: "sheet", promise: onRun(id, true) });
			}
			if (runCompressEnabled && !compressRunning) {
				starts.push({ kind: "jpg", promise: onStartCompression(id, true) });
			}
			const results = await Promise.allSettled(starts.map((start) => start.promise));
			const failures = results
				.map((result, index) => ({ result, index }))
				.filter((item): item is { result: PromiseRejectedResult; index: number } => item.result.status === "rejected");
			if (failures.length > 0) {
				// "Start selected" is one user action. If one backend rejects its
				// preflight/start while a peer already began, stop that peer so the UI
				// cannot silently continue only part of the requested workload.
				const rollback: Promise<unknown>[] = [];
				results.forEach((result, index) => {
					if (result.status !== "fulfilled") return;
					if (starts[index].kind === "sheet") {
						rollback.push(
							stopRun(id).then((stopped) => {
								setStatus(stopped);
								setIsRunning(isOmrActive(stopped.state));
							})
						);
					}
					if (starts[index].kind === "jpg") {
						rollback.push(
							stopCompression(id).then((stopped) => {
								setCompressStatus(stopped);
								setSharedCompressState(stopped.state);
							})
						);
					}
				});
				await Promise.allSettled(rollback);
				const messages = failures.map(({ result }) => result.reason?.message || "A selected program could not start.");
				alert(`Selected programs were not started together. ${messages.join(" ")}`);
			}
		} finally {
			startSelectedRef.current = false;
			setIsStarting(false);
		}
	}

	async function onStopOmr() {
		if (!sessionId) return;
		try {
			const stopped = await stopRun(sessionId);
			setStatus(stopped);
			const stillActive = isOmrActive(stopped.state);
			setIsRunning(stillActive);
		} catch (e: any) {
			alert(e?.message || "Failed to stop sheet processing.");
		}
	}

	async function onStopCompression() {
		if (!sessionId) return;
		try {
			const stopped = await stopCompression(sessionId);
			setCompressStatus(stopped);
			setSharedCompressState(stopped.state);
		} catch (e: any) {
			alert(e?.message || "Failed to stop JPG compression.");
		}
	}

	async function onStopContact() {
		if (!sessionId) return;
		try {
			setStatus(await stopContactRun(sessionId));
		} catch (e: any) {
			alert(e?.message || "Failed to stop Gemini extraction.");
		}
	}

	async function refreshRecentLogs() {
		const id = sessionIdRef.current;
		if (!id) {
			setLogLines([]);
			setLogsError("Start or restore a session before opening its logs.");
			return;
		}
		setLogsLoading(true);
		setLogsError(null);
		const requestId = ++logRequestRef.current;
		try {
			const recent = await getRecentLogs(id, RECENT_LOG_LIMIT);
			if (sessionIdRef.current !== id || logRequestRef.current !== requestId) return;
			setLogLines(recent.lines.slice(-RECENT_LOG_LIMIT));
		} catch (e: any) {
			if (sessionIdRef.current !== id || logRequestRef.current !== requestId) return;
			setLogLines([]);
			setLogsError(e?.message || "Could not load recent logs.");
		} finally {
			if (sessionIdRef.current === id && logRequestRef.current === requestId) setLogsLoading(false);
		}
	}

	async function onToggleLogs() {
		if (showLogs) {
			setShowLogs(false);
			return;
		}
		setShowLogs(true);
		await refreshRecentLogs();
	}

	async function onRunFileMatch() {
		if (!fileMatchInputPath) {
			alert("Please pick an input folder first.");
			return;
		}
		setFileMatchLoading(true);
		setFileMatchError(null);
		try {
			const id = await ensureSession();
			const result = await runFileMatch(id, fileMatchInputPath);
			setFileMatchResult(result);
		} catch (e: any) {
			setFileMatchResult(null);
			setFileMatchError(e?.message || "Failed to run file name match.");
		} finally {
			setFileMatchLoading(false);
		}
	}

	async function onOpenOutput() {
		if (!sessionId) return;
		try {
			await openOutput(sessionId, lastRunOutputPath);
		} catch (e: any) {
			alert(e?.message || "Failed to open OMR output folder.");
		}
	}

	async function onOpenJpgOutput() {
		if (!sessionId) return;
		try {
			await openOutput(sessionId, compressStatus?.outputPath || compressOutputPreviewPath);
		} catch (e: any) {
			alert(e?.message || "Failed to open JPG output folder.");
		}
	}

	async function onEditTemplate(kind: TemplateKind) {
		try {
			setEditingTemplate(kind);
			setPreviewImage("");
			setPreviewPath("");
			setPreviewError(null);
			setPreviewWarning(null);
			const res = await loadTemplate(kind);
			setTemplatePath(res.path);
			setTemplateText(res.content);
			setTemplateError(null);
			setTemplateNotice(res.exists === false ? "New starter template loaded. Save it to create the template file." : null);
			setShowEditor(true);
		} catch (e: any) {
			alert(e?.message || "Failed to load template");
		}
	}

	async function onSaveTemplate() {
		try {
			// basic JSON validation
			JSON.parse(templateText);
			// Save to the currently editing template
			const saved = await saveTemplate(editingTemplate, templateText);
			setTemplateText(saved.content);
			setTemplatePath(saved.path);
			setTemplateNotice(null);
			setShowEditor(false);
		} catch (e: any) {
			setTemplateError(e?.message || "Invalid JSON");
		}
	}

	async function onOpenTemplatesFolder() {
		try {
			await openTemplatesFolder();
		} catch (e: any) {
			alert(e?.message || "Failed to open templates folder.");
		}
	}

	async function refreshTemplatePreview(content = templateText) {
		const requestId = ++previewRequestRef.current;
		setPreviewError(null);
		setPreviewWarning(null);

		try {
			JSON.parse(content);
		} catch (e: any) {
			setPreviewImage("");
			setPreviewPath("");
			setPreviewError(e?.message || "Preview waits for valid JSON.");
			return;
		}
		if (capabilities?.platform === "macos" && !pickedInputPath) {
			setPreviewImage("");
			setPreviewPath("");
			setPreviewLoading(false);
			setPreviewError("Pick a sheet-image input folder before previewing this template.");
			return;
		}

		setPreviewLoading(true);
		try {
			const res = await previewTemplate(editingTemplate, content, pickedInputPath);
			if (previewRequestRef.current !== requestId) return;
			setPreviewImage(res.image);
			setPreviewPath(res.imagePath);
			setPreviewWarning(res.warning || null);
			setPreviewError(null);
		} catch (e: any) {
			if (previewRequestRef.current !== requestId) return;
			setPreviewImage("");
			setPreviewPath("");
			setPreviewError(e?.message || "Failed to refresh preview");
		} finally {
			if (previewRequestRef.current === requestId) {
				setPreviewLoading(false);
			}
		}
	}

	const progress = status?.progress;
	const totalFiles = progress?.total ?? 0;
	const processedFiles = progress?.processed ?? 0;
	const remainingFiles = progress?.remaining ?? 0;
	const progressPercent = totalFiles > 0 ? Math.min(100, Math.max(0, progress?.percent ?? 0)) : 0;
	const omrStage = progress?.stage || "";
	const omrStageLabels: Record<string, string> = {
		processing_images: "Processing OMR images",
		extracting_contact_info: "Finalizing Gemini contact information",
		merging_csv: "Merging result CSV",
		creating_access: "Creating Microsoft Access database",
		access_done: "Access database ready",
		access_warning: "Access export needs attention",
		cleaning_outputs: "Cleaning temporary output files",
		complete: "Output ready",
	};
	const finalizingStages = new Set(["extracting_contact_info", "merging_csv", "creating_access", "access_done", "access_warning", "cleaning_outputs"]);
	const omrProgressText = totalFiles > 0
		? (status?.omrState === "done" && status?.state === "running"
			? "OMR complete; Gemini/final output is still running"
			: status?.state === "running" && finalizingStages.has(omrStage)
			? (progress?.message || omrStageLabels[omrStage] || "Finalizing output")
			: status?.state === "done"
				? "Output ready"
				: "Processing OMR images")
		: "Waiting to start";
	const compressProgress = compressStatus?.progress;
	const contactProgress = status?.contactProgress;
	const reportedContactTotal = contactProgress?.total ?? 0;
	const contactTotal = reportedContactTotal > 0
		? reportedContactTotal
		: extractContactInfo ? totalFiles : 0;
	const contactProcessed = Math.min(contactProgress?.processed ?? 0, contactTotal);
	const contactRemaining = Math.max(contactTotal - contactProcessed, 0);
	const contactFailed = contactProgress?.failed ?? 0;
	const contactPercent = contactTotal > 0
		? Math.min(100, Math.max(0, (contactProcessed / contactTotal) * 100))
		: 0;
	const showContactProgress = extractContactInfo || contactProgress?.enabled === true;
	const compressTotal = compressProgress?.total ?? 0;
	const compressProcessed = compressProgress?.processed ?? 0;
	const compressRemaining = compressProgress?.remaining ?? 0;
	const compressPercent = compressTotal > 0 ? Math.min(100, Math.max(0, compressProgress?.percent ?? 0)) : 0;
	const formatPercent = (value: number) => Number.isInteger(value) ? `${value}%` : `${value.toFixed(1)}%`;
	const omrPercentLabel = totalFiles > 0 ? formatPercent(progressPercent) : "0%";
	const contactPercentLabel = contactTotal > 0 ? formatPercent(contactPercent) : "0%";
	const compressPercentLabel = compressTotal > 0 ? formatPercent(compressPercent) : "0%";
	const compressProgressText = compressTotal > 0
		? currentCompressState === "done"
			? "Compression complete"
			: "Compressing JPG files"
		: compressRunning
			? "Compressing JPG files"
			: "Waiting to start";
	const runnerIsContactOnly = extractContactInfo && !runOmrEnabled;
	const contactProgressText = contactTotal > 0
		? contactProcessed >= contactTotal
			? contactFailed > 0 ? "Complete with blank fields to review" : "Contact extraction complete"
			: "Reading cropped contact information"
		: extractContactInfo
			? runnerIsContactOnly ? "Waiting for sheet images" : "Waiting for OMR crops"
			: "Not enabled";
	const anyRunning = isStarting || isRunning || compressRunning;
	const effectiveCompressInputPath = compressInputPath || pickedInputPath;
	const outputName = outputDirName;
	const outputPreviewPath = pickedOutputPath || capabilities?.defaultOmrOutputPath || outputName;
	const compressOutputName = compressOutputDirName;
	const compressOutputPreviewPath = pickedCompressOutputPath || capabilities?.defaultCompressOutputPath || compressOutputName;
	const omrInputReady = Boolean(pickedInputPath);
	const jpgInputBadge = compressInputPath ? "Selected" : pickedInputPath ? "Using OMR input" : "Not selected";
	const jpgInputReady = Boolean(effectiveCompressInputPath);
	const selectedProgramCount = Number(runOmrEnabled) + Number(runCompressEnabled) + Number(extractContactInfo);
	const hasRequiredInputs = (!(runOmrEnabled || extractContactInfo) || Boolean(pickedInputPath)) && (!runCompressEnabled || Boolean(effectiveCompressInputPath));
	const geminiCredentialReady = !extractContactInfo || geminiSettings?.configured === true;
	const geminiEnvironmentManaged = geminiSettings?.source === "environment";
	const canRun = !isStarting && hasRequiredInputs && geminiCredentialReady && selectedProgramCount > 0 && (!(runOmrEnabled || extractContactInfo) || !isRunning) && (!runCompressEnabled || !compressRunning);
	const runStateLabel = status?.omrState ?? (runOmrEnabled ? (isRunning ? "running" : "idle") : "idle");
	const contactStateLabel = status?.contactState ?? (extractContactInfo ? (isRunning ? "running" : "idle") : "idle");
	const compressStateLabel = currentCompressState ?? "idle";
	const omrOutputs = status?.outputs || [];
	const csvOutput = (runnerIsContactOnly
		? omrOutputs.find((output) => output.path.toLowerCase().endsWith("_contact_info.csv"))
		: undefined) || omrOutputs.find((output) => output.type === "csv" || output.path.toLowerCase().endsWith(".csv"));
	const accessOutput = (runnerIsContactOnly
		? omrOutputs.find((output) => output.path.toLowerCase().endsWith("_contact_info.accdb"))
		: undefined) || omrOutputs.find((output) => output.type === "accdb" || output.path.toLowerCase().endsWith(".accdb"));
	const accessWarningOutput = (runnerIsContactOnly
		? omrOutputs.find((output) => output.path.toLowerCase().endsWith("_contact_info_access_export_warning.txt"))
		: undefined) || omrOutputs.find((output) => output.type === "access_warning" || output.path.toLowerCase().endsWith("_access_export_warning.txt"));
	const sheetOutputsVisible = runOmrEnabled || extractContactInfo;
	const jpgOutputsVisible = runCompressEnabled || compressRunning;
	const hasOutputChips = Boolean(
		(sheetOutputsVisible && (csvOutput || accessOutput || accessWarningOutput)) ||
		(jpgOutputsVisible && compressStatus?.state === "done" && compressStatus.outputPath)
	);
	return (
		<div className="tool-page">
			<div className="tool-tabs" role="tablist" aria-label="CRATOR tools">
				<button
					className={"tool-tab " + (activeTab === "file-match" ? "tool-tab-active" : "")}
					onClick={() => setActiveTab("file-match")}
					type="button"
					role="tab"
					aria-selected={activeTab === "file-match"}
				>
					File Name Match
				</button>
				<button
					className={"tool-tab " + (activeTab === "omr" ? "tool-tab-active" : "")}
					onClick={() => setActiveTab("omr")}
					type="button"
					role="tab"
					aria-selected={activeTab === "omr"}
				>
					OMR
				</button>
			</div>

			{activeTab === "file-match" ? (
				<div className="file-match-grid">
					<section className="panel setup-panel">
						<div className="panel-heading">
							<div>
								<p className="eyebrow">Pre-check</p>
								<h2>File name match</h2>
							</div>
							<span className={"state-chip " + (fileMatchResult?.ok ? "state-done" : fileMatchResult ? "state-error" : "")}>
								{fileMatchResult ? (fileMatchResult.ok ? "OK" : "Review") : "Ready"}
							</span>
						</div>
						<div className="explain-box">
							<strong>What this check does</strong>
							<p>
								For every subfolder, CRATOR uses the first 7 characters of the folder name as the expected file prefix. It checks direct files inside that folder, reports unexpected nested folders, and counts JPG/JPEG and TIF/TIFF files.
							</p>
							<div className="example-line">
								Example: folder <code>1234567_A</code> expects files like <code>1234567_001.jpg</code>. A file named <code>7654321_001.jpg</code> is reported as a mismatch.
							</div>
						</div>
						<div className="step-list">
							<div className={"step-row " + (fileMatchInputPath ? "step-done" : "step-active")}>
								<div className="step-index">1</div>
								<div className="step-body">
									<h3>Choose folder to inspect</h3>
									<p>CRATOR checks subfolder prefixes, nested folders, and JPG/TIF counts.</p>
									<button
										className="secondary-button"
										onClick={async () => {
											const id = await ensureSession();
											const res = await pickInputDir(id);
											setFileMatchInputPath(res.path);
										}}
										disabled={fileMatchLoading}
									>
										Pick Input Folder
									</button>
									{fileMatchInputPath ? (
										<>
											<span className="folder-status-badge folder-status-ok">Selected</span>
											<div className="path-chip path-selected">{fileMatchInputPath}</div>
										</>
									) : (
										<span className="folder-status-badge folder-status-missing">Not selected</span>
									)}
								</div>
							</div>
							<div className={"step-row " + (fileMatchInputPath ? "step-active" : "")}>
								<div className="step-index">2</div>
								<div className="step-body">
									<h3>Run folder check</h3>
									<p>Use this before processing to catch wrong file names or unexpected nested folders.</p>
									<button className="primary-button run-button" onClick={onRunFileMatch} disabled={!fileMatchInputPath || fileMatchLoading}>
										{fileMatchLoading ? "Checking..." : "Run File Name Match"}
									</button>
								</div>
							</div>
						</div>
					</section>

					<section className="panel progress-panel">
						<div className="panel-heading">
							<div>
								<p className="eyebrow">Result</p>
								<h2>Folder report</h2>
							</div>
						</div>
						{fileMatchError && <div className="notice notice-error">{fileMatchError}</div>}
						{!fileMatchResult && !fileMatchError && (
							<div className="empty-state">Pick a folder and run the check. Results will appear here.</div>
						)}
						{fileMatchResult && (
							<div className="result-stack">
								<div className={"result-banner " + (fileMatchResult.ok ? "result-ok" : "result-bad")}>
									<strong>{fileMatchResult.ok ? "Everything is okay." : "Needs attention."}</strong>
									<span>{fileMatchResult.remark}</span>
								</div>
								<div className="metric-grid">
									<div><span>Folders</span><strong>{fileMatchResult.folderCount}</strong></div>
									<div><span>Files</span><strong>{fileMatchResult.fileCount}</strong></div>
									<div><span>JPG/JPEG</span><strong>{fileMatchResult.totalJpg}</strong></div>
									<div><span>TIF/TIFF</span><strong>{fileMatchResult.totalTif}</strong></div>
								</div>

								<div className="result-section">
									<h3>Name mismatches</h3>
									{fileMatchResult.mismatches.length === 0 ? (
										<p className="positive-line">No file name prefix mismatches found.</p>
									) : (
										<div className="issue-list">
											{fileMatchResult.mismatches.map((item) => (
												<div className="issue-row" key={item.folder}>
													<strong>{item.folder}</strong>
													<span>{item.mismatchCount} file(s) do not start with {item.expectedPrefix}</span>
												</div>
											))}
										</div>
									)}
								</div>

								<div className="result-section">
									<h3>Nested folders</h3>
									{fileMatchResult.nestedFolders.length === 0 ? (
										<p className="positive-line">No unexpected nested folders found.</p>
									) : (
										<div className="issue-list">
											{fileMatchResult.nestedFolders.map((item) => (
												<div className="issue-row" key={item.folder}>
													<strong>{item.folder}</strong>
													<span>{item.nestedFolders.join(", ")}</span>
												</div>
											))}
										</div>
									)}
								</div>

								{fileMatchResult.permissionErrors.length > 0 && (
									<div className="result-section">
										<h3>Folders CRATOR could not read</h3>
										<div className="issue-list">
											{fileMatchResult.permissionErrors.map((path) => (
												<div className="issue-row" key={path}>
													<strong>Permission needed</strong>
													<span>{path}</span>
												</div>
											))}
										</div>
									</div>
								)}

								<div className="result-section">
									<h3>Folders containing TIF files</h3>
									{fileMatchResult.foldersWithTif.length === 0 ? (
										<p className="positive-line">No TIF/TIFF files found.</p>
									) : (
										<div className="issue-list">
											{fileMatchResult.foldersWithTif.slice(0, 20).map((item) => (
												<div className="issue-row" key={item.folder}>
													<strong>{item.folder}</strong>
													<span>{item.tifCount} TIF, {item.jpgCount} JPG</span>
												</div>
											))}
										</div>
									)}
								</div>
							</div>
						)}
					</section>
				</div>
			) : (
		<div className="workspace-grid">
			<section className="panel setup-panel">
				<div className="panel-heading">
					<div>
						<p className="eyebrow">Workflow</p>
						<h2>Process sheets</h2>
					</div>
				</div>

				<div className="step-list">
					<div
						className={
							"step-row " +
							(activeWorkflowStep === 1 ? "step-active " : "") +
							(!expandedWorkflowSteps[1] ? "step-collapsed" : "")
						}
						onClick={() => {
							if (!expandedWorkflowSteps[1]) toggleWorkflowStep(1);
						}}
						onKeyDown={(event) => {
							if (
								!expandedWorkflowSteps[1] &&
								event.target === event.currentTarget &&
								(event.key === "Enter" || event.key === " ")
							) {
								event.preventDefault();
								toggleWorkflowStep(1);
							}
						}}
						tabIndex={expandedWorkflowSteps[1] ? undefined : 0}
					>
						<div className="step-index">1</div>
						<div className="step-body">
							<div className="step-heading">
								<h3>Choose programs</h3>
								<button
									className="step-collapse-button"
									type="button"
									onClick={(event) => {
										event.stopPropagation();
										toggleWorkflowStep(1);
									}}
									aria-expanded={expandedWorkflowSteps[1]}
									aria-label={expandedWorkflowSteps[1] ? "Collapse step 1" : "Expand step 1"}
								>
									<svg viewBox="0 0 20 20" aria-hidden="true">
										<path d="M4 4.5 10 10l6-5.5" />
										<path d="M4 9.5 10 15l6-5.5" />
									</svg>
								</button>
							</div>
							{expandedWorkflowSteps[1] && (
								<div className="step-content">
									<p>Select any tool or run them together. Gemini can run with OMR or independently on previously processed sheet images.</p>
									<div className="program-toggle-strip">
								<label className="program-toggle">
									<input
										type="checkbox"
										checked={runOmrEnabled}
										onChange={(e) => {
											setActiveWorkflowStep(1);
											setRunOmrEnabled(e.target.checked);
										}}
										disabled={isRunning}
									/>
									<span>
										<strong>OMR Processing</strong>
										<small>CSV and Access output</small>
									</span>
								</label>
								<label className="program-toggle">
									<input
										type="checkbox"
										checked={runCompressEnabled}
										onChange={(e) => {
											setActiveWorkflowStep(1);
											setRunCompressEnabled(e.target.checked);
										}}
										disabled={compressRunning}
									/>
									<span>
										<strong>JPG Compressor</strong>
										<small>Compressed JPG copies</small>
									</span>
								</label>
							</div>
							<div className="contact-extraction-panel">
								<label className="program-toggle contact-toggle">
									<input
										type="checkbox"
										checked={extractContactInfo}
										onChange={(e) => {
											setActiveWorkflowStep(1);
											geminiSelectionTouchedRef.current = true;
											setExtractContactInfo(e.target.checked);
											if (e.target.checked && geminiSettings?.configured === false) {
												setShowAdvanced(true);
												setGeminiSettingsError(
													capabilities?.platform === "macos"
														? "Save a Gemini API key before starting contact extraction."
														: "Add the Gemini API key to gemini_config.json and restart CRATOR."
												);
											}
										}}
										disabled={isRunning}
									/>
									<span>
										<strong>Extract contact information with Gemini</strong>
										<small>With OMR: fills its four final columns. Alone: creates a contact-only CSV and Access file.</small>
									</span>
								</label>
								{extractContactInfo && geminiSettings?.configured === false && (
									<div className="inline-notice inline-error">
										{capabilities?.platform === "macos"
											? "Gemini is selected but no API key is configured. Save one in Advanced settings, or turn Gemini off."
											: "Gemini is selected but no API key is configured. Add it to gemini_config.json and restart CRATOR, or turn Gemini off."}
									</div>
								)}
							</div>
								</div>
							)}
						</div>
					</div>

					<div
						className={
							"step-row " +
							(activeWorkflowStep === 2 ? "step-active " : "") +
							(!expandedWorkflowSteps[2] ? "step-collapsed" : "")
						}
						onClick={() => {
							if (!expandedWorkflowSteps[2]) toggleWorkflowStep(2);
						}}
						onKeyDown={(event) => {
							if (
								!expandedWorkflowSteps[2] &&
								event.target === event.currentTarget &&
								(event.key === "Enter" || event.key === " ")
							) {
								event.preventDefault();
								toggleWorkflowStep(2);
							}
						}}
						tabIndex={expandedWorkflowSteps[2] ? undefined : 0}
					>
						<div className="step-index">2</div>
						<div className="step-body">
							<div className="step-heading">
								<h3>Choose folders</h3>
								<button
									className="step-collapse-button"
									type="button"
									onClick={(event) => {
										event.stopPropagation();
										toggleWorkflowStep(2);
									}}
									aria-expanded={expandedWorkflowSteps[2]}
									aria-label={expandedWorkflowSteps[2] ? "Collapse step 2" : "Expand step 2"}
								>
									<svg viewBox="0 0 20 20" aria-hidden="true">
										<path d="M4 4.5 10 10l6-5.5" />
										<path d="M4 9.5 10 15l6-5.5" />
									</svg>
								</button>
							</div>
							{expandedWorkflowSteps[2] && (
								<div className="step-content">
									<p>OMR and Gemini use the sheet-image folder. JPG can share it or use a separate folder. Output folders use defaults unless you choose another location.</p>
									<div className="folder-matrix">
								{(runOmrEnabled || extractContactInfo) && (
								<div className="folder-row">
									<div className="folder-row-heading">
										<strong>{runOmrEnabled && extractContactInfo ? "OMR + Gemini" : extractContactInfo ? "Gemini" : "OMR"}</strong>
										<span>{runnerIsContactOnly ? "Contact extraction" : "Sheet processing"}</span>
									</div>
									<div className="folder-cell">
										<div className="folder-cell-header">
											<span className="field-label">Input</span>
											<span className={"folder-status-badge " + (omrInputReady ? "folder-status-ok" : "folder-status-missing")}>
												{omrInputReady ? "Selected" : "Not selected"}
											</span>
										</div>
										<button
											className="secondary-button"
											onClick={async () => {
												setActiveWorkflowStep(2);
												const id = await ensureSession();
												const res = await pickInputDir(id);
												setPickedInputPath(res.path);
												updateWorkflowAfterFolderSelection(res.path, compressInputPath);
											}}
											disabled={isRunning}
										>
											Pick Input
										</button>
									{pickedInputPath ? <div className="path-chip path-selected">{pickedInputPath}</div> : <div className="path-chip path-muted">No sheet-image folder selected</div>}
									</div>
									<div className="folder-cell">
										<div className="folder-cell-header">
											<span className="field-label">Output</span>
											<span className={"folder-status-badge " + (pickedOutputPath ? "folder-status-ok" : "folder-status-default")}>
												{pickedOutputPath ? "Selected" : "Default output"}
											</span>
										</div>
										<div className="button-row compact-actions">
											<button
												className="secondary-button"
												onClick={async () => {
													setActiveWorkflowStep(2);
													const id = await ensureSession();
													const res = await pickOutputDir(id, "omr");
													setPickedOutputPath(res.path);
													updateWorkflowAfterFolderSelection();
												}}
												disabled={isRunning}
											>
												Pick Output
											</button>
											{pickedOutputPath && (
												<button
													className="secondary-button"
													onClick={() => {
														setActiveWorkflowStep(2);
														setPickedOutputPath(null);
														updateWorkflowAfterFolderSelection();
													}}
													disabled={isRunning}
												>
													Use Default
												</button>
											)}
										</div>
										<small>Default: Downloads / CRATOR-Outputs</small>
										<div className={"path-chip " + (pickedOutputPath ? "path-selected" : "path-default")}>{outputPreviewPath}</div>
									</div>
								</div>
								)}

								{runCompressEnabled && (
								<div className="folder-row">
									<div className="folder-row-heading">
										<strong>JPG</strong>
										<span>Compression</span>
									</div>
									<div className="folder-cell">
										<div className="folder-cell-header">
											<span className="field-label">Input</span>
											<span className={"folder-status-badge " + (jpgInputReady ? "folder-status-ok" : "folder-status-missing")}>
												{jpgInputBadge}
											</span>
										</div>
										<div className="button-row compact-actions">
											<button
												className="secondary-button"
												onClick={async () => {
													setActiveWorkflowStep(2);
													const id = await ensureSession();
													const res = await pickInputDir(id);
													setCompressInputPath(res.path);
													updateWorkflowAfterFolderSelection(pickedInputPath, res.path);
												}}
												disabled={compressRunning}
											>
												Pick Input
											</button>
											{compressInputPath && (
												<button
													className="secondary-button"
													onClick={() => {
														setActiveWorkflowStep(2);
														setCompressInputPath(null);
														updateWorkflowAfterFolderSelection(pickedInputPath, null);
													}}
													disabled={compressRunning || !pickedInputPath}
												>
													Use OMR Input
												</button>
											)}
										</div>
										<small>{compressInputPath ? "Using a separate JPG input." : "Uses OMR input by default."}</small>
										{effectiveCompressInputPath ? (
											<div className="path-chip path-selected">{effectiveCompressInputPath}</div>
										) : (
											<div className="path-chip path-muted">No JPG folder selected</div>
										)}
									</div>
									<div className="folder-cell">
										<div className="folder-cell-header">
											<span className="field-label">Output</span>
											<span className={"folder-status-badge " + (pickedCompressOutputPath ? "folder-status-ok" : "folder-status-default")}>
												{pickedCompressOutputPath ? "Selected" : "Default output"}
											</span>
										</div>
										<div className="button-row compact-actions">
											<button
												className="secondary-button"
												onClick={async () => {
													setActiveWorkflowStep(2);
													const id = await ensureSession();
													const res = await pickOutputDir(id, "jpg");
													setPickedCompressOutputPath(res.path);
													updateWorkflowAfterFolderSelection();
												}}
												disabled={compressRunning}
											>
												Pick Output
											</button>
											{pickedCompressOutputPath && (
												<button
													className="secondary-button"
													onClick={() => {
														setActiveWorkflowStep(2);
														setPickedCompressOutputPath(null);
														updateWorkflowAfterFolderSelection();
													}}
													disabled={compressRunning}
												>
													Use Default
												</button>
											)}
										</div>
										<small>Default: Downloads / CRATOR-Compressed-JPG</small>
										<div className={"path-chip " + (pickedCompressOutputPath ? "path-selected" : "path-default")}>{compressOutputPreviewPath}</div>
									</div>
								</div>
								)}
									</div>
								</div>
							)}
						</div>
					</div>

					<div className={"step-row " + (activeWorkflowStep === 3 ? "step-active" : "")}>
						<div className="step-index">3</div>
						<div className="step-body">
							<h3>Start selected programs</h3>
							<div className="step-content">
								<p>Selected programs start together. OMR/Gemini and JPG compression can be stopped separately.</p>
								<button className="primary-button run-button" onClick={onRunSelected} disabled={!canRun}>
									{isStarting ? "Starting selected work..." : anyRunning ? "Running selected work..." : "Start Selected"}
								</button>
								{runCompressEnabled && isRunning && !compressRunning && (
									<button className="secondary-button late-start-button" onClick={() => onStartCompression()} disabled={!effectiveCompressInputPath}>
										Start JPG Compressor Too
									</button>
								)}
							</div>
						</div>
					</div>
				</div>

				<div className="advanced-panel">
					<button className="advanced-toggle" onClick={() => setShowAdvanced((value) => !value)} type="button">
						<span>Advanced settings</span>
						<span>{showAdvanced ? "Hide" : "Show"}</span>
					</button>
					{showAdvanced && (
						<div className="advanced-body">
							<div className="advanced-actions">
								<button className="secondary-button" onClick={() => onEditTemplate("main")} disabled={isStarting || isRunning}>
									Edit Main Layout
								</button>
								<button className="secondary-button" onClick={() => onEditTemplate("default")} disabled={isStarting || isRunning}>
									Edit No-Marker Layout
								</button>
								{capabilities?.platform === "macos" && (
									<button className="secondary-button" onClick={onOpenTemplatesFolder} disabled={isStarting || isRunning} type="button">
										Open Templates Folder
									</button>
								)}
							</div>
							{runOmrEnabled && (<>
							<label className="check-row" htmlFor="setlayout">
								<input id="setlayout" type="checkbox" checked={setLayout} onChange={(e) => setSetLayout(e.target.checked)} />
										<span>Open layout calibration windows only (diagnostic; no output is created)</span>
							</label>
							<div>
								<label htmlFor="numThreads" className="field-label">
									Processing threads
								</label>
								<input
									id="numThreads"
									type="number"
									min="1"
									max={capabilities?.max_omr_threads ?? 1}
									className="number-input"
									value={numThreads}
									onChange={(e) => {
										const input = e.target.value;
										if (input === '') {
											setNumThreads(1);
										} else {
											const val = parseInt(input);
											if (!isNaN(val) && val >= 1) {
												setNumThreads(val);
											}
										}
									}}
									onBlur={(e) => {
										const val = parseInt(e.target.value) || 4;
										setNumThreads(Math.max(1, Math.min(capabilities?.max_omr_threads ?? val, val)));
									}}
									disabled={isRunning}
								/>
								<p className="field-note">
									{capabilities
										? `${capabilities.logical_processors} logical processors detected. Worker headroom (not locked CPU cores): ${capabilities.system_reserve} system, ${capabilities.gemini_crop_reserve} Gemini crop/encode, ${capabilities.jpg_worker_reserve} JPG. OMR range: 1-${capabilities.max_omr_threads}; recommended ${capabilities.recommended_omr_threads}.`
										: "Detecting the safe OMR thread range..."}
								</p>
							</div>
							</>)}
							{extractContactInfo && (
								<div className={`gemini-settings-grid${capabilities?.platform === "macos" ? "" : " single-column"}`}>
									<div className="contact-concurrency-control">
										<label htmlFor="infoThreads" className="field-label">Gemini request concurrency</label>
										<input
											id="infoThreads"
											type="number"
											min="1"
											max="16"
											className="number-input"
											value={infoThreads}
											onChange={(e) => setInfoThreads(Math.max(1, parseInt(e.target.value) || 1))}
											onBlur={(e) => setInfoThreads(Math.max(1, Math.min(16, parseInt(e.target.value) || 8)))}
											disabled={isRunning}
										/>
										<p className="field-note">Recommended: 8. This controls simultaneous Gemini requests and is independent of OMR threads.</p>
									</div>
									{capabilities?.platform === "macos" && (
									<div className="gemini-key-control">
										<div className="gemini-key-heading">
											<label htmlFor="geminiApiKey" className="field-label">Gemini API key</label>
											<span className={`folder-status-badge ${geminiSettings?.configured ? "folder-status-ok" : "folder-status-missing"}`}>
												{geminiSettings?.configured ? "Configured" : "Not configured"}
											</span>
										</div>
										<input
											id="geminiApiKey"
											type="password"
											className="text-input"
											value={geminiApiKey}
											onChange={(event) => setGeminiApiKey(event.target.value)}
											placeholder={geminiSettings?.configured ? "Enter a replacement key" : "Enter your Gemini API key"}
											autoComplete="new-password"
											disabled={geminiSettingsBusy || isRunning || geminiEnvironmentManaged}
										/>
										<div className="button-row compact-actions">
											<button className="secondary-button" type="button" onClick={onSaveGeminiApiKey} disabled={geminiSettingsBusy || isRunning || geminiEnvironmentManaged || geminiApiKey.trim().length < 16}>
												{geminiSettingsBusy ? "Saving..." : geminiSettings?.configured ? "Replace key" : "Save key"}
											</button>
											{geminiSettings?.source === "macos_keychain" && (
												<button className="secondary-button" type="button" onClick={onRemoveGeminiApiKey} disabled={geminiSettingsBusy || isRunning}>Remove stored key</button>
											)}
										</div>
										<p className="field-note">
											{geminiEnvironmentManaged
												? "The key is supplied by the launch environment and must be changed outside CRATOR."
												: "The app stores this in macOS Keychain. The key is never shown again."}
										</p>
										{geminiSettingsMessage && <div className="inline-notice inline-success">{geminiSettingsMessage}</div>}
										{geminiSettingsError && <div className="inline-notice inline-error">{geminiSettingsError}</div>}
									</div>
									)}
								</div>
							)}
						</div>
					)}
				</div>
			</section>

			<section className="panel progress-panel" aria-live="polite">
				<div className="panel-heading">
					<div>
						<p className="eyebrow">Run monitor</p>
						<h2>Progress</h2>
					</div>
					<span className="state-chip">{anyRunning ? "Running" : "Ready"}</span>
				</div>

				<div className="process-grid">
					{runOmrEnabled && (
					<div className="process-card">
						<div className="process-card-heading">
							<div>
								<h3>OMR Processing</h3>
								<p>Reads sheets and creates the result CSV.</p>
							</div>
							<span className={"state-chip state-" + runStateLabel}>{runStateLabel}</span>
						</div>
						<div className="progress-topline">
							<span>{omrProgressText}</span>
							<span className="progress-meter">
								<strong className="progress-percent-pill">{omrPercentLabel}</strong>
								<span className="progress-file-count">{processedFiles}/{totalFiles || 0} files</span>
							</span>
						</div>
						<div className="progress-track" aria-label="OMR processing progress" aria-valuenow={progressPercent} aria-valuemin={0} aria-valuemax={100} role="progressbar">
							<div className="progress-fill" style={{ width: `${progressPercent}%` }} />
						</div>
						<div className="progress-stats">
							<div>
								<span>Completed</span>
								<strong>{processedFiles}</strong>
							</div>
							<div>
								<span>Remaining</span>
								<strong>{remainingFiles}</strong>
							</div>
							<div>
								<span>Total</span>
								<strong>{totalFiles || "-"}</strong>
							</div>
						</div>
						<div className="button-row">
							<button className="danger-button" onClick={onStopOmr} disabled={!isRunning || !isOmrActive(runStateLabel)}>
								Stop OMR
							</button>
						</div>
					</div>
					)}

					{showContactProgress && (
						<div className="process-card">
							<div className="process-card-heading">
								<div>
									<h3>Gemini Contact Extraction</h3>
									<p>Reads only the cropped contact band for the four final columns.</p>
								</div>
								<span className={"state-chip state-" + contactStateLabel}>
									{contactStateLabel}
								</span>
							</div>
							<div className="progress-topline">
								<span>{contactProgressText}</span>
								<span className="progress-meter">
									<strong className="progress-percent-pill progress-percent-pill-contact">{contactPercentLabel}</strong>
									<span className="progress-file-count">{contactProcessed}/{contactTotal || 0} files</span>
								</span>
							</div>
							<div className="progress-track" aria-label="Gemini contact extraction progress" aria-valuenow={contactPercent} aria-valuemin={0} aria-valuemax={100} role="progressbar">
								<div className="progress-fill progress-fill-contact" style={{ width: `${contactPercent}%` }} />
							</div>
							<div className="progress-stats">
								<div>
									<span>Completed</span>
									<strong>{contactProcessed}</strong>
								</div>
								<div>
									<span>Remaining</span>
									<strong>{contactRemaining}</strong>
								</div>
								<div>
									<span>Failed / skipped</span>
									<strong>{contactFailed}</strong>
								</div>
							</div>
							{(contactStateLabel === "running" || contactStateLabel === "queued" || contactStateLabel === "stopping") && (
								<div className="button-row">
									<button className="danger-button" onClick={runnerIsContactOnly ? onStopOmr : onStopContact} disabled={!isRunning}>
										Stop Gemini
									</button>
								</div>
							)}
						</div>
					)}

					{(runCompressEnabled || compressRunning) && (
					<div className="process-card">
						<div className="process-card-heading">
							<div>
								<h3>JPG Compressor</h3>
								<p>Creates compressed JPG copies from JPG/TIF files.</p>
							</div>
							<span className={"state-chip state-" + compressStateLabel}>{compressStateLabel}</span>
						</div>
						<div className="progress-topline">
							<span>{compressProgressText}</span>
							<span className="progress-meter">
								<strong className="progress-percent-pill progress-percent-pill-alt">{compressPercentLabel}</strong>
								<span className="progress-file-count">{compressProcessed}/{compressTotal || 0} files</span>
							</span>
						</div>
						<div className="progress-track" aria-label="JPG compression progress" aria-valuenow={compressPercent} aria-valuemin={0} aria-valuemax={100} role="progressbar">
							<div className="progress-fill progress-fill-alt" style={{ width: `${compressPercent}%` }} />
						</div>
						<div className="progress-stats">
							<div>
								<span>Completed</span>
								<strong>{compressProcessed}</strong>
							</div>
							<div>
								<span>Remaining</span>
								<strong>{compressRemaining}</strong>
							</div>
							<div>
								<span>Total</span>
								<strong>{compressTotal || "-"}</strong>
							</div>
						</div>
						<div className="button-row">
							<button className="secondary-button" onClick={() => onStartCompression()} disabled={!effectiveCompressInputPath || compressRunning}>
								Start JPG Only
							</button>
							<button className="danger-button" onClick={onStopCompression} disabled={!compressRunning}>
								Stop JPG
							</button>
						</div>
					</div>
					)}
				</div>

				{status?.state === "error" && (
					<div className="notice notice-error">
						{status.error || (status.returnCode !== undefined ? `Process exited with code ${status.returnCode}` : "Processing failed. Open recent logs below for details.")}
					</div>
				)}
				{status?.warnings?.map((warning) => (
					<div className="notice" key={warning}>{warning}</div>
				))}
				{hasOutputChips && (
					<div className="output-chip-grid" aria-label="Output files">
						{sheetOutputsVisible && csvOutput && (
							<div className="output-chip">
								<span>{runnerIsContactOnly ? "Contact CSV" : "OMR CSV"}</span>
								<strong>Ready</strong>
								<code>{csvOutput.path}</code>
							</div>
						)}
						{sheetOutputsVisible && accessOutput && (
							<div className="output-chip">
								<span>Access DB</span>
								<strong>Ready</strong>
								<code>{accessOutput.path}</code>
							</div>
						)}
						{sheetOutputsVisible && accessWarningOutput && (
							<div className="output-chip output-chip-warning">
								<span>Access DB</span>
								<strong>{capabilities?.platform === "macos" ? "Access export needs runtime repair" : "Needs Access installed"}</strong>
								<code>{accessWarningOutput.path}</code>
							</div>
						)}
						{(runCompressEnabled || compressRunning) && compressStatus?.state === "done" && compressStatus.outputPath && (
							<div className="output-chip">
								<span>JPG Output</span>
								<strong>Ready</strong>
								<code>{compressStatus.outputPath}</code>
							</div>
						)}
					</div>
				)}
				{(runCompressEnabled || compressRunning) && compressStatus?.state === "error" && (
					<div className="notice notice-error">
						JPG compression needs attention. {compressStatus.errors[0] || "Open recent logs below for details."}
					</div>
				)}

				<div className="log-drawer">
					<div className="log-toggle-row">
						<button
							className="secondary-button log-toggle"
							type="button"
							onClick={() => void onToggleLogs()}
							disabled={!sessionId || (!showLogs && logsLoading)}
						>
							{showLogs ? "Hide logs" : logsLoading ? "Loading logs..." : "Show recent logs"}
						</button>
						{showLogs && (
							<button
								className="secondary-button"
								type="button"
								onClick={() => void refreshRecentLogs()}
								disabled={logsLoading || !sessionId}
							>
								{logsLoading ? "Refreshing..." : "Refresh recent logs"}
							</button>
						)}
					</div>
					{showLogs && (
						<div className="log-window" aria-live="polite" aria-busy={logsLoading}>
							{logsLoading ? (
								<div className="log-empty">Loading the latest {RECENT_LOG_LIMIT} troubleshooting lines...</div>
							) : logsError ? (
								<div className="log-empty">{logsError}</div>
							) : logLines.length === 0 ? (
								<div className="log-empty">No recent log lines are available.</div>
							) : (
								logLines.join("\n")
							)}
						</div>
					)}
					<small className="field-note">Logs are not streamed in the background. This loads only the latest {RECENT_LOG_LIMIT} lines when requested.</small>
				</div>
				<div className="button-row output-actions">
					{(runOmrEnabled || extractContactInfo) && (
						<button className="success-button" onClick={onOpenOutput} disabled={!sessionId}>
							{runOmrEnabled && extractContactInfo ? "Open Final Output" : runnerIsContactOnly ? "Open Gemini Output" : "Open OMR Output"}
						</button>
					)}
					{(runCompressEnabled || compressRunning) && (
						<button className="success-button" onClick={onOpenJpgOutput} disabled={!sessionId}>
							Open JPG Output
						</button>
					)}
				</div>
			</section>
		</div>
			)}

			{showEditor && (
				<div className="modal-backdrop">
					<div className="editor-modal" role="dialog" aria-modal="true" aria-label="Template editor">
						<div className="modal-heading">
							<div className="modal-title">
								<span>{editingTemplate === "default" ? "No-Marker" : "Main OMR"} Template</span>
								{" - "}
								<code>{templatePath}</code>
							</div>
							<button className="secondary-button" onClick={() => setShowEditor(false)}>Close</button>
						</div>
						<div className="editor-grid">
							<div className="editor-pane">
								<textarea
									className="template-textarea"
									value={templateText}
									onChange={(e) => {
										setTemplateText(e.target.value);
										setTemplateNotice(null);
									}}
									spellCheck={false}
								/>
								{templateNotice && <div className="inline-notice inline-success">{templateNotice}</div>}
								{templateError && <div className="inline-notice inline-error">{templateError}</div>}
								<div className="button-row">
									<button className="primary-button" onClick={onSaveTemplate} disabled={isStarting || isRunning}>Save</button>
									<button
										className="secondary-button"
										onClick={() => {
											try {
												JSON.parse(templateText);
												setTemplateError(null);
												setTemplateNotice("JSON is valid.");
											} catch (e: any) {
												setTemplateNotice(null);
												setTemplateError(e?.message || "Invalid JSON");
											}
										}}
									>
										Validate JSON
									</button>
									<button className="secondary-button" onClick={() => refreshTemplatePreview()} disabled={previewLoading}>
										{previewLoading ? "Refreshing..." : "Refresh Preview"}
									</button>
								</div>
							</div>
							<div className="editor-pane">
								<div className="preview-caption">
									{previewPath
										? <>Preview image: <code>{previewPath}</code></>
										: capabilities?.platform === "macos"
											? "Pick a sheet-image input folder before previewing the template."
											: "Preview uses the picked input folder, or inputs/New_OMR.jpg when no folder is picked."}
								</div>
								<div className="preview-frame">
									{previewImage ? (
										<img src={previewImage} alt="Template layout preview" />
									) : (
										<div className="preview-empty">
											{previewLoading ? "Rendering preview..." : "Template preview will appear here."}
										</div>
									)}
									{previewLoading && previewImage && (
										<div className="preview-loading">
											Refreshing...
										</div>
									)}
								</div>
								{previewWarning && <div className="inline-notice inline-warning">{previewWarning}</div>}
								{previewError && <div className="inline-notice inline-error">{previewError}</div>}
							</div>
						</div>
					</div>
				</div>
			)}
		</div>
	);
}
