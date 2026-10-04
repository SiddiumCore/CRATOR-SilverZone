import type { Guide } from "./content";
import { chapterBlocks, walk } from "./parse";

/** First route segments an `app:` link may open. */
const APP_ROUTES = ["process", "results", "evaluate", "templates", "tools", "settings", "guide"];

/**
 * Development-only consistency check of the chapter files: duplicate ids,
 * `guide:` links to ids that do not exist, `##`/`###` without `{#id}`, unknown
 * icons and constructs outside the format. One console warning lists them all
 * with file and line. content.ts calls it behind `import.meta.env.DEV`, so it
 * is not part of production builds.
 */
export function checkGuide(guide: Guide, iconNames: string[]): void {
	const problems: string[] = [];
	const note = (file: string, line: number, message: string) => problems.push(`${file}:${line}  ${message}`);
	const missingShots: string[] = [];
	for (const chapter of guide.chapters) {
		const file = chapter.file;
		for (const problem of chapter.problems) note(file, problem.line, problem.message);
		if (!chapter.icon) note(file, 1, "Front matter has no icon");
		else if (!iconNames.includes(chapter.icon)) note(file, 1, `Unknown icon "${chapter.icon}" (use one of: ${iconNames.join(", ")})`);
		for (const topic of chapter.sections.flatMap((section) => [section, ...section.subs])) {
			if (topic.autoId) continue;
			if (!/^[a-z0-9-]+$/.test(topic.id)) note(file, topic.line, `Id "${topic.id}" should use only a-z, 0-9 and "-"`);
			else if (!topic.id.startsWith(`${chapter.id}-`)) note(file, topic.line, `Id "${topic.id}" should start with the chapter id "${chapter.id}-"`);
		}
		walk(
			chapterBlocks(chapter),
			(block) => {
				if (block.t !== "figure") return;
				if (!block.src.startsWith("shot:")) {
					note(file, block.line, `Image "${block.src}" should be a screenshot: ![caption](shot:${chapter.id}-...)`);
					return;
				}
				const id = block.src.slice(5).trim();
				if (!id.startsWith(`${chapter.id}-`)) note(file, block.line, `Screenshot id "${id}" should start with "${chapter.id}-"`);
				if (!block.alt) note(file, block.line, `Screenshot "${id}" has no caption`);
				if (!guide.shots.has(id)) missingShots.push(id);
			},
			(node, block) => {
				if (node.t === "image") note(file, block.line, `Screenshot "${node.src}" should be on its own line (shown as a small link)`);
				if (node.t === "text" && /\p{Emoji_Presentation}/u.test(node.v)) note(file, block.line, "Emoji in the text (the format allows none)");
				if (node.t !== "link") return;
				const href = node.href;
				if (href.startsWith("guide:")) {
					const id = href.slice(6).trim();
					if (!guide.byId.has(id)) note(file, block.line, `Link to unknown guide id "${id}"`);
				} else if (href.startsWith("app:")) {
					const route = href.slice(4).replace(/^#?\/?/, "");
					if (!APP_ROUTES.includes(route.split(/[/?]/)[0])) note(file, block.line, `Link "${href}" opens an unknown screen`);
				} else if (href.startsWith("#")) {
					note(file, block.line, `Link "${href}": write guide:${href.slice(1)}`);
				} else if (!/^(https?:|mailto:)/i.test(href)) {
					note(file, block.line, `Link "${href}" is not guide:, app: or https: (shown as plain text)`);
				}
			},
		);
	}
	for (const duplicate of guide.duplicates) note(duplicate.file, duplicate.line, `Duplicate id "${duplicate.id}" (first defined in ${duplicate.first}); links go to the first one`);
	if (problems.length) console.warn(`[guide] ${problems.length} content ${problems.length === 1 ? "problem" : "problems"}:\n${problems.join("\n")}`);
	if (missingShots.length) console.info(`[guide] ${missingShots.length} ${missingShots.length === 1 ? "screenshot is" : "screenshots are"} not captured yet: ${missingShots.join(", ")}`);
}
