import { checkGuide } from "./checks";
import { chapterBlocks, parseChapter, walk, type Chapter, type Section, type Topic } from "./parse";

/*
 * Guide content: every chapter file in ./content and every screenshot in
 * ./shots, bundled into the guide's own lazy chunk (nothing here loads at app
 * start). Chapters are parsed once, when the guide first opens.
 */

const files = import.meta.glob("./content/*.md", { query: "?raw", import: "default", eager: true }) as Record<string, string>;
const shotFiles = import.meta.glob("./shots/*.{webp,png,jpg}", { query: "?url", import: "default", eager: true }) as Record<string, string>;

/** Icon names a chapter may use in its front matter (see Knowledge/CRATOR/04_Runbooks/In-app Guide Authoring.md). */
export const GUIDE_ICON_NAMES = ["Rocket", "Play", "ListChecks", "ChartBar", "SquaresFour", "PencilRuler", "Palette", "Printer", "Toolbox", "Gear", "Keyboard", "BookOpen", "Question"];

/** Where an id points: a chapter (section null), a `##` section, or a `###` sub-section. */
export type Place = { chapter: Chapter; section: Section | null; sub: Topic | null; title: string };

export type Guide = {
	chapters: Chapter[];
	byId: Map<string, Place>;
	/** Screenshot id (file name without extension) to its URL. */
	shots: Map<string, string>;
	/** Ids defined more than once (the first one wins). */
	duplicates: Array<{ id: string; file: string; line: number; first: string }>;
};

const SHOT_PREFERENCE: Record<string, number> = { webp: 3, png: 2, jpg: 1 };

function build(): Guide {
	const chapters = Object.entries(files)
		.map(([path, raw]) => parseChapter(raw, path))
		.sort((a, b) => a.order - b.order || a.file.localeCompare(b.file));
	const byId = new Map<string, Place>();
	const duplicates: Guide["duplicates"] = [];
	const add = (id: string, place: Place, line: number) => {
		const existing = byId.get(id);
		if (existing) duplicates.push({ id, file: place.chapter.file, line, first: existing.chapter.file });
		else byId.set(id, place);
	};
	for (const chapter of chapters) {
		add(chapter.id, { chapter, section: null, sub: null, title: chapter.title }, 1);
		for (const section of chapter.sections) {
			add(section.id, { chapter, section, sub: null, title: section.title }, section.line);
			for (const sub of section.subs) add(sub.id, { chapter, section, sub, title: sub.title }, sub.line);
		}
	}
	const shots = new Map<string, string>();
	const chosen = new Map<string, number>();
	for (const [path, url] of Object.entries(shotFiles)) {
		const match = /([^/\\]+)\.(webp|png|jpg)$/i.exec(path);
		if (!match) continue;
		const rank = SHOT_PREFERENCE[match[2].toLowerCase()] ?? 0;
		if ((chosen.get(match[1]) ?? -1) < rank) {
			chosen.set(match[1], rank);
			shots.set(match[1], url);
		}
	}
	return { chapters, byId, shots, duplicates };
}

export const GUIDE: Guide = build();

// Development only: the whole check (and its module) is left out of production builds.
if (import.meta.env.DEV) checkGuide(GUIDE, GUIDE_ICON_NAMES);

/**
 * The place an id points to. An id that is not in the guide (yet) still opens
 * its chapter when it starts with a chapter id ("results-xyz" opens Results);
 * otherwise null (the guide home).
 */
export function resolveTarget(id: string | null | undefined): Place | null {
	if (!id) return null;
	const exact = GUIDE.byId.get(id);
	if (exact) return exact;
	let best: Chapter | null = null;
	for (const chapter of GUIDE.chapters) if (id.startsWith(`${chapter.id}-`) && (!best || chapter.id.length > best.id.length)) best = chapter;
	return best ? (GUIDE.byId.get(best.id) ?? null) : null;
}

/** URL of a `shot:<id>` screenshot, or undefined while it has not been captured. */
export function shotUrl(id: string): string | undefined {
	return GUIDE.shots.get(id);
}

const figureCache = new WeakMap<Chapter, Array<{ id: string; alt: string }>>();

/** Screenshots of a chapter in reading order (the lightbox steps through them). */
export function chapterFigures(chapter: Chapter): Array<{ id: string; alt: string }> {
	let figures = figureCache.get(chapter);
	if (!figures) {
		const found: Array<{ id: string; alt: string }> = [];
		walk(
			chapterBlocks(chapter),
			(block) => {
				if (block.t === "figure" && block.src.startsWith("shot:")) found.push({ id: block.src.slice(5).trim(), alt: block.alt });
			},
			(node) => {
				if (node.t === "image" && node.src.startsWith("shot:")) found.push({ id: node.src.slice(5).trim(), alt: node.alt });
			},
		);
		figures = found;
		figureCache.set(chapter, figures);
	}
	return figures;
}
