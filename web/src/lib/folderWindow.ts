import { useSyncExternalStore } from "react";
import { ApiError } from "../api/http";

/**
 * One folder window at a time (owner, 10 November 2026: "No multiple open browser popups, they keep opening
 * after cutting, why is pop up happening in background"). Every Browse click used to open its own folder
 * window; it took a moment to appear and could land behind the browser, so it was clicked again. While one is
 * open, every Browse button waits (PathPicker) and another click only says so. The agent also refuses a
 * second window (409, another CRATOR tab) and opens the one window in front.
 */

export const FOLDER_WINDOW_OPEN = "The folder window is already open. Choose a folder there, or close it first.";

export class FolderWindowOpen extends Error {
	constructor() {
		super(FOLDER_WINDOW_OPEN);
	}
}

let open = false;
const listeners = new Set<() => void>();
const notify = () => listeners.forEach((listener) => listener());

/** Runs ``pick`` (a request that opens a folder window) unless one is already open. */
export async function oneFolderWindow<T>(pick: () => Promise<T>): Promise<T> {
	if (open) throw new FolderWindowOpen();
	open = true;
	notify();
	try {
		return await pick();
	} finally {
		open = false;
		notify();
	}
}

export const folderWindowIsOpen = () => open;

/** True while a folder window opened from this tab is open. */
export function useFolderWindowOpen(): boolean {
	return useSyncExternalStore(
		(listener) => {
			listeners.add(listener);
			return () => {
				listeners.delete(listener);
			};
		},
		folderWindowIsOpen,
		folderWindowIsOpen,
	);
}

/** "A folder window is already open": this tab's, or another tab's (the agent answers 409). */
export const isFolderWindowOpen = (error: unknown) => error instanceof FolderWindowOpen || (error instanceof ApiError && error.status === 409);

/** Says so when ``error`` is "a folder window is already open" (a note, not an error); true when it was. */
export function sayFolderWindowOpen(error: unknown, toast: (kind: "info", title: string, body?: string) => void): boolean {
	if (!isFolderWindowOpen(error)) return false;
	toast("info", "The folder window is already open", "Choose a folder there, or close it first.");
	return true;
}
