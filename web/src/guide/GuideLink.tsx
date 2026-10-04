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
