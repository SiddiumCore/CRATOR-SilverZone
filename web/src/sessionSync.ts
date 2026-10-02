export type SharedRunTab = "file-match" | "omr";

export type SharedRunSession = {
	version: 1;
	updatedAt: number;
	sourceTabId: string;
	sessionId: string | null;
	activeTab: SharedRunTab;
	isRunning: boolean;
	compressState: string | null;
	pickedInputPath: string | null;
	pickedOutputPath: string | null;
	compressInputPath: string | null;
	pickedCompressOutputPath: string | null;
	fileMatchInputPath: string | null;
	lastRunOutputPath: string | null;
	runOmrEnabled: boolean;
	runCompressEnabled: boolean;
	extractContactInfo: boolean;
	numThreads: number;
	infoThreads: number;
};

const STORAGE_KEY = "crator-shared-run-session-v1";
const CHANNEL_NAME = "crator-shared-run-session";
const MAX_STORED_SESSION_AGE_MS = 30 * 60 * 1000;
const ACTIVE_COMPRESS_STATES = new Set(["queued", "running", "stopping"]);

let publishChannel: BroadcastChannel | null | undefined;

function isRecord(value: unknown): value is Record<string, unknown> {
	return typeof value === "object" && value !== null;
}

function readStringOrNull(value: unknown): string | null {
	return typeof value === "string" ? value : null;
}

function parseSharedRunSession(value: unknown): SharedRunSession | null {
	if (!isRecord(value)) return null;
	if (value.version !== 1) return null;
	if (typeof value.updatedAt !== "number" || !Number.isFinite(value.updatedAt)) return null;
	if (typeof value.sourceTabId !== "string") return null;
	if (value.activeTab !== "file-match" && value.activeTab !== "omr") return null;

	return {
		version: 1,
		updatedAt: value.updatedAt,
		sourceTabId: value.sourceTabId,
		sessionId: readStringOrNull(value.sessionId),
		activeTab: value.activeTab,
		isRunning: value.isRunning === true,
		compressState: readStringOrNull(value.compressState),
		pickedInputPath: readStringOrNull(value.pickedInputPath),
		pickedOutputPath: readStringOrNull(value.pickedOutputPath),
		compressInputPath: readStringOrNull(value.compressInputPath),
		pickedCompressOutputPath: readStringOrNull(value.pickedCompressOutputPath),
		fileMatchInputPath: readStringOrNull(value.fileMatchInputPath),
		lastRunOutputPath: readStringOrNull(value.lastRunOutputPath),
		runOmrEnabled: typeof value.runOmrEnabled === "boolean" ? value.runOmrEnabled : true,
		runCompressEnabled: typeof value.runCompressEnabled === "boolean" ? value.runCompressEnabled : true,
		extractContactInfo: typeof value.extractContactInfo === "boolean" ? value.extractContactInfo : true,
		numThreads: typeof value.numThreads === "number" ? Math.max(1, Math.trunc(value.numThreads)) : 4,
		infoThreads: typeof value.infoThreads === "number" ? Math.max(1, Math.min(16, value.infoThreads)) : 8,
	};
}

function parseStoredRunSession(raw: string | null): SharedRunSession | null {
	if (!raw) return null;
	try {
		return parseSharedRunSession(JSON.parse(raw));
	} catch {
		return null;
	}
}

function getPublishChannel() {
	if (publishChannel !== undefined) return publishChannel;
	try {
		publishChannel = new BroadcastChannel(CHANNEL_NAME);
	} catch {
		publishChannel = null;
	}
	return publishChannel;
}

export function sharedRunSessionHasActiveWork(session: SharedRunSession) {
	return session.isRunning || ACTIVE_COMPRESS_STATES.has(session.compressState || "");
}

export function clearSharedRunSession() {
	try {
		window.localStorage.removeItem(STORAGE_KEY);
	} catch {
		// Cross-tab sync is best effort; the backend polling path still works.
	}
}

export function readSharedRunSession(): SharedRunSession | null {
	try {
		const session = parseStoredRunSession(window.localStorage.getItem(STORAGE_KEY));
		if (!session) return null;
		if (
			Date.now() - session.updatedAt > MAX_STORED_SESSION_AGE_MS ||
			!sharedRunSessionHasActiveWork(session)
		) {
			clearSharedRunSession();
			return null;
		}
		return session;
	} catch {
		return null;
	}
}

export function publishSharedRunSession(session: SharedRunSession) {
	try {
		window.localStorage.setItem(STORAGE_KEY, JSON.stringify(session));
	} catch {
		// Cross-tab sync is best effort; the backend polling path still works.
	}

	try {
		getPublishChannel()?.postMessage(session);
	} catch {
		// Ignore browsers or privacy modes that reject BroadcastChannel.
	}
}

export function subscribeSharedRunSession(
	tabId: string,
	onSession: (session: SharedRunSession) => void,
) {
	const onStorage = (event: StorageEvent) => {
		if (event.key !== STORAGE_KEY) return;
		const session = parseStoredRunSession(event.newValue);
		if (!session || session.sourceTabId === tabId || !sharedRunSessionHasActiveWork(session)) return;
		onSession(session);
	};

	let channel: BroadcastChannel | null = null;
	try {
		channel = new BroadcastChannel(CHANNEL_NAME);
		channel.onmessage = (event: MessageEvent<unknown>) => {
			const session = parseSharedRunSession(event.data);
			if (!session || session.sourceTabId === tabId || !sharedRunSessionHasActiveWork(session)) return;
			onSession(session);
		};
	} catch {
		channel = null;
	}

	window.addEventListener("storage", onStorage);
	return () => {
		window.removeEventListener("storage", onStorage);
		channel?.close();
	};
}
