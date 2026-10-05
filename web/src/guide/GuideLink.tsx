import { Question } from "@phosphor-icons/react";
import { href } from "../lib/router";

/*
 * Small pieces of the guide that other screens use. This module is part of the
 * main bundle, so it must stay tiny: no chapter content, no parser.
 */

/** Hash link to a guide section or chapter (`#/guide?s=<id>`); no id = the guide home. */
export function guideHref(id?: string | null): string {
	return id ? href("guide", { s: id }) : href("guide");
}

const RETURN_KEY = "crator-guide-return";
const isGuideHash = (hash: string) => hash === "#/guide" || hash.startsWith("#/guide?") || hash.startsWith("#/guide/");

/** Where this tab's guide was opened from, and how many guide pages it has gone through since. */
export type GuideReturn = { hash: string; steps: number };

/**
 * Called on every route change (App): remembers the screen the guide was opened
 * from in this tab, so Esc can take the reader back there (sessionStorage is per tab).
 */
export function trackGuideReturn(previousHash: string, nextHash: string): void {
	if (previousHash === nextHash) return; // first render, not a navigation
	try {
		if (!isGuideHash(nextHash)) {
			sessionStorage.removeItem(RETURN_KEY);
			return;
		}
		if (!isGuideHash(previousHash)) {
			// (no hash = the start screen, Process)
			sessionStorage.setItem(RETURN_KEY, JSON.stringify({ hash: previousHash || "#/process", steps: 1 } satisfies GuideReturn));
			return;
		}
		const saved = guideReturn();
		if (saved) sessionStorage.setItem(RETURN_KEY, JSON.stringify({ ...saved, steps: saved.steps + 1 }));
	} catch {
		/* storage blocked: Esc then falls back to closing the tab or the home screen */
	}
}

/** The screen this tab's guide was opened from, or null (opened in its own tab, or directly). */
export function guideReturn(): GuideReturn | null {
	try {
		const saved = JSON.parse(sessionStorage.getItem(RETURN_KEY) ?? "null") as GuideReturn | null;
		return saved && typeof saved.hash === "string" && !isGuideHash(saved.hash) && saved.steps >= 1 ? saved : null;
	} catch {
		return null;
	}
}

/** Screens whose unsaved work must not be left to read the guide: it opens in a new tab there. */
export function guideOpensInNewTab(path: string[], query?: URLSearchParams): boolean {
	const [page, action] = path;
	return (page === "templates" && ["draw", "edit", "design", "print"].includes(action ?? "")) || (page === "evaluate" && Boolean(query?.get("dir")));
}

/**
 * The guide chapter for a screen, used by F1: the route's first segments to a
 * chapter id (null for screens without a chapter).
 */
export function guideChapterFor(path: string[]): string | null {
	const [page = "process", action] = path;
	if (page === "templates") {
		if (action === "draw" || action === "edit") return "drawer";
		if (action === "design") return "designer";
		if (action === "print") return "printing";
		return "templates";
	}
	return ["process", "results", "evaluate", "tools", "settings"].includes(page) ? page : null;
}

/**
 * A small "?" button beside a control or panel title that opens the guide at
 * the matching section. `title` is the section title shown in the tooltip.
 * `newTab` opens it in a new browser tab: screens that hold unsaved work
 * (editors, the answer key) keep it open instead of asking to leave.
 *
 *   <GuideLink id="results-filters" title="Filters" />
 */
export function GuideLink({ id, title, size = "sm", className = "", newTab = false }: { id: string; title: string; size?: "sm" | "md"; className?: string; newTab?: boolean }) {
	return (
		<a
			className={`icon-btn ${size === "sm" ? "sm" : ""} ${className}`}
			href={guideHref(id)}
			{...(newTab ? { target: "_blank", rel: "noopener" } : {})}
			aria-label={`Guide: ${title}${newTab ? " (opens in a new tab)" : ""}`}
			data-tip={`Guide: ${title}`}
			data-tip-desc={newTab ? "Opens in a new tab, so your unsaved work here stays open." : undefined}
			// Inside a clickable row or card header, only the link reacts.
			onClick={(event) => event.stopPropagation()}
		>
			<Question size={size === "sm" ? 15 : 17} />
		</a>
	);
}
