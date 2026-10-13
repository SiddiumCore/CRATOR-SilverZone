import { useSyncExternalStore } from "react";

// One preference for every reading panel in this browser profile.
const STORAGE_KEY = "crator-reading-expanded";
const listeners = new Set<() => void>();
let expanded = false;
let initialized = false;

function readStoredState() {
	try {
		expanded = window.localStorage.getItem(STORAGE_KEY) === "true";
	} catch {
		// Keep the in-memory preference when storage is unavailable.
	}
	initialized = true;
}

function snapshot() {
	if (!initialized) readStoredState();
	return expanded;
}

function notify() {
	listeners.forEach((listener) => listener());
}

function onStorage(event: StorageEvent) {
	if (event.key === STORAGE_KEY || event.key === null) {
		readStoredState();
		notify();
	}
}

function subscribe(listener: () => void) {
	if (!listeners.size) window.addEventListener("storage", onStorage);
	listeners.add(listener);
	return () => {
		listeners.delete(listener);
		if (!listeners.size) window.removeEventListener("storage", onStorage);
	};
}

export function useReadingDisclosure(): [boolean, () => void] {
	const open = useSyncExternalStore(subscribe, snapshot, () => false);
	const toggle = () => {
		expanded = !snapshot();
		try {
			window.localStorage.setItem(STORAGE_KEY, String(expanded));
		} catch {
			// The disclosure still works for this session.
		}
		notify();
	};
	return [open, toggle];
}
