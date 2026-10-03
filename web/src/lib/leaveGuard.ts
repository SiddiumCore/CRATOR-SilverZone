import { useCallback, useEffect, useRef } from "react";
import { useConfirm } from "../ui";
import { navigate } from "./router";

/**
 * Ask before leaving a screen with unsaved work: sidebar links, Back, typed
 * URLs and closing the tab.
 *
 * Fragment navigation fires `popstate` synchronously, before the queued
 * `hashchange` the router listens to. Restoring the URL there means the route
 * never changes and the screen stays mounted while the user decides.
 */
export function useLeaveGuard(dirty: boolean, title = "Leave without saving?", body = "Your changes on this screen will be lost.") {
	const confirm = useConfirm();
	const dirtyRef = useRef(dirty);
	dirtyRef.current = dirty;
	const allowLeave = useRef(false);
	const hereRef = useRef(window.location.hash);

	useEffect(() => {
		// While mounted and settled, the current URL is "here" (covers in-place
		// URL replacements such as a draft becoming a saved template).
		if (!allowLeave.current) hereRef.current = window.location.hash;
	});

	useEffect(() => {
		if (!dirty) return;
		const handler = (event: BeforeUnloadEvent) => {
			event.preventDefault();
			event.returnValue = "";
		};
		window.addEventListener("beforeunload", handler);
		return () => window.removeEventListener("beforeunload", handler);
	}, [dirty]);

	useEffect(() => {
		const onNavigate = () => {
			const target = window.location.hash;
			if (allowLeave.current || !dirtyRef.current || target === hereRef.current) return;
			window.history.replaceState(null, "", hereRef.current);
			void confirm({ title, body, confirmLabel: "Leave", cancelLabel: "Stay", danger: true }).then((ok) => {
				if (!ok) return;
				allowLeave.current = true;
				window.location.hash = target;
			});
		};
		window.addEventListener("popstate", onNavigate);
		window.addEventListener("hashchange", onNavigate);
		return () => {
			window.removeEventListener("popstate", onNavigate);
			window.removeEventListener("hashchange", onNavigate);
		};
	}, [body, confirm, title]);

	/** Navigate away, asking first when there is unsaved work. */
	const leave = useCallback(
		async (path: string, query?: Record<string, string>) => {
			if (dirtyRef.current) {
				const ok = await confirm({ title, body, confirmLabel: "Leave", cancelLabel: "Stay", danger: true });
				if (!ok) return;
			}
			allowLeave.current = true;
			navigate(path, query);
		},
		[body, confirm, title],
	);

	/**
	 * Let the next URL change through without asking (e.g. right after saving,
	 * when the dirty flag has been cleared but React has not re-rendered yet).
	 */
	const allowNext = useCallback(() => {
		allowLeave.current = true;
		window.setTimeout(() => {
			allowLeave.current = false;
			hereRef.current = window.location.hash;
		}, 0);
	}, []);

	return { leave, allowNext };
}
