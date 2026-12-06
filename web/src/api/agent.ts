import type { FinishStep } from "./largeRuns";
import { clampAtOnce } from "../lib/aiRate";
import { BASE, parseError } from "./http";
export type TemplateKind = "main" | "default";

export async function createSession(): Promise<string> {
	const r = await fetch(`${BASE}/session`, { method: "POST" });
	if (!r.ok) throw new Error("Failed to create session");
	const j = await r.json();
	return j.sessionId as string;
}

/**
 * How a run reads handwriting (Process screen). Each box is read the way it is set in the
 * template; Offline only stops a run from using AI.
 * - "template" (As set in the template): boxes set to Offline offline, boxes set to AI with AI
 *   (offline instead, or blank for several values without a box for each, when AI is not set up).
 * - "local" (Offline only): no AI; boxes set to AI that hold several values without a box for each stay blank.
 * - "off": no box is read.
 */
export type HandwritingChoice = "template" | "local" | "off";

/** What a run chose and what each reader read (run summary and status; src/generic/handwriting_plan.py). */
export type HandwritingRecord = {
	/** "ai": a run of the round-4 choice (every box with AI). */
	choice: HandwritingChoice | "ai";
	/** The reader that ran: each box as set ("template") or offline only ("local"); null for Off. Missing on older runs. */
	engine?: "template" | "local" | null;
	offline: string[];
	ai: string[];
	/** Boxes left blank: several values in one box, which only AI can read. */
	skipped: Array<{ name: string; values: string[] }>;
	/** Boxes set to AI that were read offline (Offline only, or no AI key). */
	aiReadOffline?: string[];
	/** As set in the template was chosen, but no AI key was set up: the boxes set to AI were read offline or left blank. */
	noKey?: boolean;
};

export async function startRun(
	sessionId: string,
	opts: {
		templateId?: string;
		outputFormats?: string[];
		setLayout?: boolean;
		inputDirName?: string;
		outputDirName?: string;
		inputDirPath?: string;
		outputDirPath?: string;
		numThreads?: number;
		/** Older agents only understand this: read every handwriting zone with the template's engines. */
		extractContactInfo?: boolean;
		contactInfoOnly?: boolean;
		infoThreads?: number;
		reserveForJpg?: boolean;
		/** The run's handwriting choice (wins over extractContactInfo on agents that know it). */
		handwritingEngine?: HandwritingChoice;
		/** Write into "<output>/<scans folder> YYYY-MM-DD HH.MM" instead of replacing the output folder's results. */
		newFolderPerRun?: boolean;
		/** When the batch is done, read its unsure handwriting with AI (agents with the "aiUnsureAfter" feature). */
		aiUnsureAfter?: boolean;
		/** When the batch is done: "batch" sends every sheet's boxes set to AI in a Google batch (half price,
		 * the result files are written when AI's answers are in), "now" its unsure sheets at once (agents with "aiBatch"). */
		aiAfter?: "batch" | "now" | "off";
		/** The batch's own name (agents with "runLabel"). */
		runLabel?: string;
		/** SilverZone (agents with "bundleLayout"): outputDirPath is the output folder; the batch is named after its
		 * bundles and its files go to the output folder's CSV, Excel and Access folders, its record to Batches. */
		bundleLayout?: boolean;
		/** The name to save the batch as when it is already there: its own (replace) or a copy, "E2_E4 (2)". */
		batchName?: string;
		/** JPG copies of the scans in <output>/Compressed Files while the sheets are read (agents with "processCompress"). */
		compressJpg?: boolean;
		/** Save JPG copies in (ADR-067): the folder that holds the bundle folders of the copies; none: Compressed Files. */
		copiesDir?: string | null;
		/** When the batch is done, the scans read go to Processed_files, those not read to Error_files (agents with
		 * "fileMoves"); the folders chosen, or none for the ones inside the scanned sheets folder. */
		moveScans?: boolean;
		processedDir?: string | null;
		errorDir?: string | null;
		/** Offline handwriting on the graphics card: "auto" (Automatic) or "off" (Settings, ADR-059). */
		handwritingDevice?: "auto" | "off";
	},
): Promise<{
	started: boolean; runDir: string; total: number; numThreads: number; mode: string; handwriting?: HandwritingRecord;
	batchName?: string | null; outputRoot?: string | null; compression?: CompressStatus | null; compressError?: string | null;
}> {
	const fd = new FormData();
	if (opts.templateId) fd.append("templateId", opts.templateId);
	if (opts.outputFormats?.length) fd.append("outputFormats", opts.outputFormats.join(","));
	if (opts.setLayout) fd.append("setLayout", "true");
	if (opts.inputDirName) fd.append("inputDirName", opts.inputDirName);
	if (opts.outputDirName) fd.append("outputDirName", opts.outputDirName);
	if (opts.inputDirPath) fd.append("inputDirPath", opts.inputDirPath);
	if (opts.outputDirPath) fd.append("outputDirPath", opts.outputDirPath);
	if (opts.numThreads) fd.append("numThreads", Math.max(1, Math.trunc(opts.numThreads)).toString());
	if (opts.extractContactInfo) fd.append("extractContactInfo", "true");
	if (opts.contactInfoOnly) fd.append("contactInfoOnly", "true");
	if (opts.infoThreads) fd.append("infoThreads", clampAtOnce(opts.infoThreads).toString());
	if (opts.reserveForJpg) fd.append("reserveForJpg", "true");
	if (opts.handwritingEngine) fd.append("handwritingEngine", opts.handwritingEngine);
	if (opts.newFolderPerRun) fd.append("newFolderPerRun", "true");
	if (opts.aiUnsureAfter) fd.append("aiUnsureAfter", "true");
	if (opts.aiAfter) fd.append("aiAfter", opts.aiAfter);
	if (opts.runLabel?.trim()) fd.append("runLabel", opts.runLabel.trim());
	if (opts.bundleLayout) fd.append("bundleLayout", "true");
	if (opts.batchName) fd.append("batchName", opts.batchName);
	if (opts.compressJpg) fd.append("compressJpg", "true");
	if (opts.compressJpg && opts.copiesDir) fd.append("copiesDir", opts.copiesDir);
	if (opts.moveScans) {
		fd.append("moveScans", "true");
		if (opts.processedDir) fd.append("processedDir", opts.processedDir);
		if (opts.errorDir) fd.append("errorDir", opts.errorDir);
	}
	if (opts.handwritingDevice) fd.append("handwritingDevice", opts.handwritingDevice);

	const r = await fetch(`${BASE}/session/${sessionId}/run`, {
		method: "POST",
		body: fd,
	});
	if (!r.ok) {
		throw await parseError(r, "Failed to start run");
	}
	return r.json();
}

export type RunProgress = { processed: number; total: number; remaining: number; percent: number; status?: string; file?: string; stage?: string; message?: string; finish?: FinishStep | null };
/** ``device``: where the offline handwriting is being read, in the Process screen's words (ADR-059). */
export type ContactProgress = RunProgress & { enabled: boolean; failed: number; device?: string };
export type Status = {
	state: "idle" | "queued" | "running" | "finalizing" | "stopping" | "done" | "error" | "stopped";
	mode?: "omr" | "contact_only" | "combined";
	omrState?: string | null;
	contactState?: string | null;
	outputs?: { path: string; type: string }[];
	error?: string;
	warnings?: string[];
	/** After the batch: whether its unsure handwriting was sent to AI (a handwriting job Results follows), or why not. */
	aiUnsure?: { started: boolean; jobId?: string; reason?: string };
	/** The Google batch started when the batch was done ("batch" choice), or why it could not start. */
	aiBatch?: { started: boolean; reason?: string; batch?: { mode?: "now"; windowsOnly?: boolean } | null };
	returnCode?: number;
	progress?: RunProgress;
	contactProgress?: ContactProgress;
	templateId?: string;
	templateName?: string;
	runDir?: string;
	counts?: { total: number; ok: number; review: number; error: number };
	rate?: number | null;
	seconds?: number;
	workers?: { processes: number; threadsPerProcess: number; threads?: number };
	/** Sheets scanned upside down and read upright (ADR-063). */
	turned?: number;
	numThreads?: number;
	handwriting?: HandwritingRecord;
	/** The run's id (run.json runId) and, when its result files could not be written, the step and why (ADR-056). */
	runId?: string;
	finishError?: { step: string | null; error: string };
	/** When each part of the run started and ended, seconds since 1970 (agents of ADR-067; missing from earlier ones). */
	times?: RunTimes;
};
/** The run's parts in time (status.json "times", ADR-067). */
export type RunTimes = { start?: number; reading?: number; readEnd?: number; handwritingEnd?: number; finishStart?: number; finishEnd?: number; aiStart?: number; end?: number };
export type CompressStatus = {
	state: "idle" | "queued" | "running" | "stopping" | "done" | "error" | "stopped";
	inputPath?: string;
	outputPath?: string;
	/** How many images are compressed at once (null: an older agent's four). */
	workers?: number | null;
	progress: RunProgress;
	messages: string[];
	errors: string[];
	/** What the job does now (ADR-067): copying; waiting (every copy made, the reading still goes on: a copy of a sheet
	 * scanned upside down is turned when it ends); turning (`turning` copies). Missing from earlier agents. */
	stage?: "copying" | "waiting" | "turning" | null;
	turning?: number | null;
	/** Seconds since 1970: started, the last copy made, ended. */
	started?: number | null;
	made?: number | null;
	ended?: number | null;
};
export type RecentLogs = { lines: string[]; limit: number };
export type FileMatchResult = {
	ok: boolean;
	remark: string;
	inputPath: string;
	folderCount: number;
	fileCount: number;
	totalTif: number;
	totalJpg: number;
	mismatches: Array<{ folder: string; mismatchCount: number; expectedPrefix: string }>;
	nestedFolders: Array<{ folder: string; nestedFolders: string[] }>;
	foldersWithTif: Array<{ folder: string; tifCount: number; jpgCount: number }>;
	folderRows: Array<{ folder: string; expectedPrefix: string; mismatchCount: number; nestedCount: number; tifCount: number; jpgCount: number }>;
	permissionErrors: string[];
};

export async function getStatus(sessionId: string): Promise<Status> {
	const r = await fetch(`${BASE}/session/${sessionId}/status`);
	if (!r.ok) throw new Error("Failed to get status");
	return r.json();
}

export async function getRecentLogs(sessionId: string, limit = 20): Promise<RecentLogs> {
	const safeLimit = Math.max(1, Math.min(20, Math.trunc(limit) || 20));
	const r = await fetch(`${BASE}/session/${sessionId}/logs/tail?limit=${safeLimit}`);
	if (!r.ok) {
		const j = await r.json().catch(() => null);
		// A published Pages UI can be newer than an installed v1.1.1 agent. Its
		// legacy stream is opened only after the user asks for logs, bounded in
		// browser memory, and closed as soon as the initial replay becomes idle.
		if (r.status === 404 && j?.detail === "Not Found") {
			return getLegacyRecentLogs(sessionId, safeLimit);
		}
		throw new Error(j?.detail || "Failed to get recent logs");
	}
	return r.json();
}

function getLegacyRecentLogs(sessionId: string, limit: number): Promise<RecentLogs> {
	return new Promise((resolve, reject) => {
		const lines: string[] = [];
		const stream = new EventSource(`${BASE}/session/${sessionId}/logs/stream`);
		let finished = false;
		let idleTimer: number | undefined;
		let maximumTimer: number | undefined;

		const cleanup = () => {
			if (idleTimer !== undefined) window.clearTimeout(idleTimer);
			if (maximumTimer !== undefined) window.clearTimeout(maximumTimer);
			stream.close();
		};
		const finish = () => {
			if (finished) return;
			finished = true;
			cleanup();
			resolve({ lines: lines.slice(-limit), limit });
		};
		const finishAfterIdle = () => {
			if (idleTimer !== undefined) window.clearTimeout(idleTimer);
			idleTimer = window.setTimeout(finish, 150);
		};

		maximumTimer = window.setTimeout(finish, 2000);
		stream.onmessage = (event) => {
			try {
				const payload = JSON.parse(event.data);
				if (payload.message) {
					lines.push(String(payload.message));
					if (lines.length > limit) lines.splice(0, lines.length - limit);
				}
			} catch {
				// Ignore a malformed legacy diagnostic line without losing the tail.
			}
			finishAfterIdle();
		};
		stream.onerror = () => {
			if (lines.length > 0) {
				finish();
				return;
			}
			if (finished) return;
			finished = true;
			cleanup();
			reject(new Error("Failed to get recent logs"));
		};
	});
}

export async function openOutput(sessionId: string, outputPath: string | null) {
	const body = outputPath ? JSON.stringify({ outputPath }) : JSON.stringify({});
	const r = await fetch(`${BASE}/session/${sessionId}/open_output`, {
		method: "POST",
		headers: outputPath ? { "Content-Type": "application/json" } : {},
		body: body
	});
	if (!r.ok) {
		const j = await r.json().catch(() => null);
		throw new Error(j?.detail || "Failed to open output folder");
	}
	return r.json();
}

export async function pickInputDir(sessionId: string) {
	const r = await fetch(`${BASE}/session/${sessionId}/pick_input_dir`, { method: "POST" });
	if (!r.ok) throw new Error("Failed to select input folder");
	return r.json() as Promise<{ ok: boolean; path: string }>;
}

export async function pickOutputDir(sessionId: string, purpose: "omr" | "jpg" = "omr") {
	const r = await fetch(`${BASE}/session/${sessionId}/pick_output_dir?purpose=${purpose}`, { method: "POST" });
	if (!r.ok) throw new Error("Failed to select output folder");
	return r.json() as Promise<{ ok: boolean; path: string }>;
}

export type SystemCapabilities = {
	downloadsPath: string;
	defaultOmrOutputPath: string;
	defaultCompressOutputPath: string;
	platform: string;
	logical_processors: number;
	system_reserve: number;
	gemini_crop_reserve: number;
	jpg_worker_reserve: number;
	max_omr_threads: number;
	recommended_omr_threads: number;
	jpg_max_workers: number;
	offline_handwriting_reserve?: number;
	/** What the run endpoint understands beyond the original contract ("handwritingEngine", "handwritingTemplate", "newFolderPerRun",
	 * "bundleLayout", "processCompress"); missing on older agents. */
	features?: string[];
	/** Images compressed at once when only compressing (agents with "processCompress"). */
	jpgOnlyWorkers?: number;
};
export async function getSystemPaths(geminiEnabled = false, jpgEnabled = false, offlineHandwriting = false): Promise<SystemCapabilities> {
	const query = new URLSearchParams({ geminiEnabled: String(geminiEnabled), jpgEnabled: String(jpgEnabled), offlineHandwriting: String(offlineHandwriting) });
	const r = await fetch(`${BASE}/system/paths?${query}`);
	if (!r.ok) throw new Error("Failed to get system paths");
	return r.json();
}

export type GeminiSettings = {
	configured: boolean;
	source: "environment" | "config_file" | "macos_keychain" | "windows_credential" | "none" | string;
	model: string;
	/** Windows: the gemini_config.json the key is read from. */
	configPath?: string | null;
};

export async function getGeminiSettings(): Promise<GeminiSettings> {
	const r = await fetch(`${BASE}/gemini/settings`);
	if (!r.ok) throw new Error("Failed to read the AI settings");
	return r.json();
}

export async function saveGeminiApiKey(apiKey: string): Promise<GeminiSettings> {
	const r = await fetch(`${BASE}/gemini/settings`, {
		method: "PUT",
		headers: { "Content-Type": "application/json" },
		body: JSON.stringify({ apiKey }),
	});
	if (!r.ok) {
		const j = await r.json().catch(() => null);
		throw new Error(j?.detail || "Failed to save the Gemini API key");
	}
	return r.json();
}

export async function removeGeminiApiKey(): Promise<GeminiSettings> {
	const r = await fetch(`${BASE}/gemini/settings`, { method: "DELETE" });
	if (!r.ok) {
		const j = await r.json().catch(() => null);
		throw new Error(j?.detail || "Failed to remove the Gemini API key");
	}
	return r.json();
}

export async function shutdownAgent(): Promise<{ ok: boolean; message: string }> {
	const r = await fetch(`${BASE}/shutdown`, { method: "POST" });
	if (!r.ok) throw new Error("Failed to close CRATOR");
	return r.json();
}

export type UpdaterState =
	| "idle"
	| "checking"
	| "available"
	| "current"
	| "check_failed"
	| "downloading"
	| "validating"
	| "ready"
	| "downloaded"
	| "installing"
	| "updated"
	| "failed"
	| "rolled_back"
	| "renewal_required"
	| "blocked"
	| "verification_failed"
	| "website_required"
	| "managed"
	| "stale"
	| "no_asset";

export type UpdaterStatus = {
	appId: string;
	currentVersion: string;
	latestVersion: string | null;
	updateAvailable: boolean;
	busy: boolean;
	packaged: boolean;
	supported: boolean;
	platform: string;
	installMode: "automatic" | "assisted" | string;
	notes?: string;
	siteUrl?: string | null;
	updatesDisabled?: boolean;
	updatePolicyOn?: boolean;
	disableUpdates?: boolean;
	assetName?: string;
	downloadUrl?: string;
	releaseUrl?: string;
	downloadPath?: string;
	archiveOpened?: boolean;
	message: string;
	state: UpdaterState;
	error?: string;
	assetSize?: number;
	bytesDownloaded?: number;
	downloadPercent?: number;
};
async function updaterRequest(path: string, method: "GET" | "POST"): Promise<UpdaterStatus> {
	const r = await fetch(`${BASE}/updater/${path}`, { method });
	if (!r.ok) {
		const j = await r.json().catch(() => null);
		throw new Error(j?.detail || "Updater request failed");
	}
	return r.json();
}
export const getUpdaterStatus = () => updaterRequest("status", "GET");
export async function saveUpdateSettings(disableUpdates: boolean): Promise<UpdaterStatus> {
	const response = await fetch(`${BASE}/updater/settings`, {
		method: "PUT",
		headers: { "Content-Type": "application/json" },
		body: JSON.stringify({ disableUpdates }),
	});
	if (!response.ok) throw await parseError(response, "Update setting could not be saved.");
	return response.json();
}
export const checkForUpdates = () => updaterRequest("check", "POST");
export async function installUpdate(): Promise<UpdaterStatus & { started: boolean; targetVersion: string; requiresManualInstall?: boolean }> {
	const r = await fetch(`${BASE}/updater/install`, { method: "POST" });
	if (!r.ok) {
		const j = await r.json().catch(() => null);
		throw new Error(j?.detail || "Update installation failed");
	}
	return r.json();
}

export async function getActiveSessions(): Promise<{ sessions: Array<{ sessionId: string; state: string; mode?: string | null; omrState?: string | null; contactState?: string | null; compressState?: string | null; inputPath?: string; omrInputPath?: string | null; compressInputPath?: string | null; outputPath?: string; numThreads?: number | null; infoThreads?: number | null; startedAt?: number | null }> }> {
	const r = await fetch(`${BASE}/sessions/active`);
	if (!r.ok) throw new Error("Failed to get active sessions");
	return r.json();
}

export async function openTemplate(sessionId: string, kind: TemplateKind) {
	const fd = new FormData();
	fd.append("kind", kind);
	const r = await fetch(`${BASE}/session/${sessionId}/open_template`, { method: "POST", body: fd });
	if (!r.ok) {
		const j = await r.json().catch(() => null);
		throw new Error(j?.detail || "Failed to open template");
	}
	return r.json();
}

export async function stopRun(sessionId: string): Promise<Status> {
	const r = await fetch(`${BASE}/session/${sessionId}/stop`, { method: "POST" });
	if (!r.ok) {
		const j = await r.json().catch(() => null);
		throw new Error(j?.detail || "Failed to stop OMR processing");
	}
	return r.json();
}

export async function stopContactRun(sessionId: string): Promise<Status> {
	const r = await fetch(`${BASE}/session/${sessionId}/contact/stop`, { method: "POST" });
	if (!r.ok) {
		const j = await r.json().catch(() => null);
		throw new Error(j?.detail || "Failed to stop handwriting reading");
	}
	return r.json();
}

export async function runFileMatch(sessionId: string, inputDirPath?: string | null): Promise<FileMatchResult> {
	const fd = new FormData();
	if (inputDirPath) fd.append("inputDirPath", inputDirPath);
	const r = await fetch(`${BASE}/session/${sessionId}/file_match/run`, { method: "POST", body: fd });
	if (!r.ok) {
		const j = await r.json().catch(() => null);
		throw new Error(j?.detail || "Failed to run file name match");
	}
	return r.json();
}

/** `bundleLayout` (Process, compress only): outputDirPath is the output folder; the JPGs go to its Compressed Files folder. */
export async function startCompression(sessionId: string, opts: { inputDirPath?: string; outputDirPath?: string; outputDirName?: string; bundleLayout?: boolean; copiesDir?: string | null }): Promise<CompressStatus> {
	const fd = new FormData();
	if (opts.inputDirPath) fd.append("inputDirPath", opts.inputDirPath);
	if (opts.outputDirPath) fd.append("outputDirPath", opts.outputDirPath);
	if (opts.outputDirName) fd.append("outputDirName", opts.outputDirName);
	if (opts.bundleLayout) fd.append("bundleLayout", "true");
	if (opts.bundleLayout && opts.copiesDir) fd.append("copiesDir", opts.copiesDir);
	const r = await fetch(`${BASE}/session/${sessionId}/compress/start`, { method: "POST", body: fd });
	if (!r.ok) {
		const j = await r.json().catch(() => null);
		throw new Error(j?.detail || "Failed to start JPG compression");
	}
	return r.json();
}

export async function getCompressionStatus(sessionId: string, includeLogs = false): Promise<CompressStatus> {
	const r = await fetch(`${BASE}/session/${sessionId}/compress/status?includeLogs=${includeLogs ? "true" : "false"}`);
	if (!r.ok) {
		const j = await r.json().catch(() => null);
		throw new Error(j?.detail || "Failed to get JPG compression status");
	}
	return r.json();
}

export async function stopCompression(sessionId: string): Promise<CompressStatus> {
	const r = await fetch(`${BASE}/session/${sessionId}/compress/stop`, { method: "POST" });
	if (!r.ok) {
		const j = await r.json().catch(() => null);
		throw new Error(j?.detail || "Failed to stop JPG compression");
	}
	return r.json();
}

export async function loadTemplate(kind: TemplateKind) {
	const r = await fetch(`${BASE}/templates?kind=${kind}`);
	if (!r.ok) {
		const j = await r.json().catch(() => null);
		throw new Error(j?.detail || "Failed to load template");
	}
	return r.json() as Promise<{ path: string; content: string; exists?: boolean; starter?: boolean }>;
}

export async function saveTemplate(kind: TemplateKind, content: string) {
	const fd = new FormData();
	fd.append("kind", kind);
	fd.append("content", content);
	const r = await fetch(`${BASE}/templates`, { method: "POST", body: fd });
	if (!r.ok) {
		const j = await r.json().catch(() => null);
		throw new Error(j?.detail || "Failed to save template");
	}
	return r.json() as Promise<{ ok: boolean; path: string; content: string }>;
}

export async function openTemplatesFolder() {
	const r = await fetch(`${BASE}/templates/open_folder`, { method: "POST" });
	if (!r.ok) {
		const j = await r.json().catch(() => null);
		throw new Error(j?.detail || "Failed to open templates folder");
	}
	return r.json() as Promise<{ ok: boolean; path: string }>;
}

export async function previewTemplate(kind: TemplateKind, content: string, inputDirPath?: string | null) {
	const fd = new FormData();
	fd.append("kind", kind);
	fd.append("content", content);
	if (inputDirPath) fd.append("inputDirPath", inputDirPath);
	const r = await fetch(`${BASE}/templates/preview`, { method: "POST", body: fd });
	if (!r.ok) {
		const j = await r.json().catch(() => null);
		throw new Error(j?.detail || "Failed to render template preview");
	}
	return r.json() as Promise<{ image: string; imagePath: string; width: number; height: number; warning?: string | null }>;
}

