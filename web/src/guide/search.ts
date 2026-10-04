import { GUIDE } from "./content";
import { blocksText, type Chapter, type Section, type Topic } from "./parse";

/*
 * Guide search: one entry per chapter introduction, `##` section and `###`
 * sub-section. The index is built once, on the first search. Ranking: title
 * and keyword words weigh most, then the parent section, then the text;
 * prefix matching (as you type), light stemming (filters = filter) and one
 * typing mistake for words of 5+ letters (two for 9+).
 */

export type Entry = {
	id: string;
	chapter: Chapter;
	section: Section | null;
	sub: Topic | null;
	title: string;
	/** Where it is, outermost first (chapter, then section). Empty for a chapter's own entry. */
	crumbs: string[];
	text: string;
	normTitle: string;
	normText: string;
	/** Reading order across the whole guide. */
	order: number;
};

export type Hit = { entry: Entry; score: number; terms: string[] };
export type SearchResult = { hits: Hit[]; total: number; partial: boolean };
export type Part = { text: string; hit: boolean };

const TITLE = 12;
const KEYWORD = 8;
const PARENT = 3;
const CHAPTER = 1.5;

const STOPWORDS = new Set(["a", "an", "the", "to", "of", "in", "on", "for", "and", "or", "is", "are", "how", "do", "does", "i", "my", "can", "what", "where", "when", "why", "it", "this", "that", "be", "at", "as", "me", "you", "your", "with", "from", "by"]);

/** Lower case without accents (é = e). */
export function normalize(text: string): string {
	return text.toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "");
}

export function tokenize(text: string): string[] {
	return normalize(text).match(/[\p{L}\p{N}]+/gu) ?? [];
}

/**
 * Very light English stemming, used only to match words with each other (query
 * and guide words go through the same function): plural, then -ing/-ed.
 * prints = printed = printing = print, verified = verifies = verify,
 * settings = setting (but not "set": the answer-key sets are another topic).
 */
function stem(word: string): string {
	let base = word;
	if (base.length > 4 && base.endsWith("ies")) base = `${base.slice(0, -3)}y`;
	else if (base.length > 4 && /(ss|x|z|ch|sh)es$/.test(base)) base = base.slice(0, -2);
	else if (base.length > 3 && base.endsWith("s") && !base.endsWith("ss")) base = base.slice(0, -1);
	if (base.length > 5 && base.endsWith("ing")) base = base.slice(0, -3);
	else if (base.length > 4 && base.endsWith("ed")) base = base.slice(0, -2).replace(/i$/, "y");
	return base;
}

type Index = {
	entries: Entry[];
	postings: Map<string, Array<[number, number]>>;
	vocabulary: string[];
	stems: Map<string, string[]>;
};

let cached: Index | null = null;

function addWords(scores: Map<string, number>, text: string, weight: number) {
	for (const word of new Set(tokenize(text))) scores.set(word, (scores.get(word) ?? 0) + weight);
}

function buildIndex(): Index {
	const entries: Entry[] = [];
	const postings = new Map<string, Array<[number, number]>>();
	const add = (entry: Entry, fields: { keywords: string[]; parentTitle?: string; parentKeywords?: string[] }) => {
		const scores = new Map<string, number>();
		addWords(scores, entry.title, TITLE);
		addWords(scores, fields.keywords.join(" "), KEYWORD);
		if (fields.parentTitle) addWords(scores, fields.parentTitle, PARENT);
		if (fields.parentKeywords?.length) addWords(scores, fields.parentKeywords.join(" "), PARENT);
		addWords(scores, `${entry.chapter.title} ${entry.chapter.keywords.join(" ")}`, CHAPTER);
		const counts = new Map<string, number>();
		for (const word of tokenize(entry.text)) counts.set(word, (counts.get(word) ?? 0) + 1);
		for (const [word, count] of counts) scores.set(word, (scores.get(word) ?? 0) + 1 + Math.log(Math.min(count, 12)));
		const at = entries.length;
		entry.order = at;
		entries.push(entry);
		for (const [word, score] of scores) {
			const list = postings.get(word);
			if (list) list.push([at, score]);
			else postings.set(word, [[at, score]]);
		}
	};
	for (const chapter of GUIDE.chapters) {
		const intro = [chapter.summary, blocksText(chapter.intro)].filter(Boolean).join(" ");
		add(makeEntry(chapter.id, chapter, null, null, chapter.title, [], intro), { keywords: chapter.keywords });
		for (const section of chapter.sections) {
			add(makeEntry(section.id, chapter, section, null, section.title, [chapter.title], blocksText(section.blocks)), { keywords: section.keywords });
			for (const sub of section.subs) {
				add(makeEntry(sub.id, chapter, section, sub, sub.title, [chapter.title, section.title], blocksText(sub.blocks)), { keywords: sub.keywords, parentTitle: section.title, parentKeywords: section.keywords });
			}
		}
	}
	const vocabulary = [...postings.keys()].sort();
	const stems = new Map<string, string[]>();
	for (const word of vocabulary) {
		const key = stem(word);
		const list = stems.get(key);
		if (list) list.push(word);
		else stems.set(key, [word]);
	}
	return { entries, postings, vocabulary, stems };
}

function makeEntry(id: string, chapter: Chapter, section: Section | null, sub: Topic | null, title: string, crumbs: string[], text: string): Entry {
	return { id, chapter, section, sub, title, crumbs, text, normTitle: tokenize(title).join(" "), normText: tokenize(text).join(" "), order: 0 };
}

function index(): Index {
	if (!cached) cached = buildIndex();
	return cached;
}

function lowerBound(list: string[], value: string): number {
	let low = 0;
	let high = list.length;
	while (low < high) {
		const middle = (low + high) >> 1;
		if (list[middle] < value) low = middle + 1;
		else high = middle;
	}
	return low;
}

/** Optimal string alignment distance is at most `max` (insert, delete, change, swap two letters). */
function withinEdits(a: string, b: string, max: number): boolean {
	if (Math.abs(a.length - b.length) > max) return false;
	const width = b.length + 1;
	let older = new Uint8Array(width);
	let previous = new Uint8Array(width);
	let current = new Uint8Array(width);
	for (let column = 0; column < width; column += 1) previous[column] = column;
	for (let row = 1; row <= a.length; row += 1) {
		current[0] = row;
		let rowMin = row;
		for (let column = 1; column < width; column += 1) {
			const cost = a[row - 1] === b[column - 1] ? 0 : 1;
			let value = Math.min(previous[column] + 1, current[column - 1] + 1, previous[column - 1] + cost);
			if (row > 1 && column > 1 && a[row - 1] === b[column - 2] && a[row - 2] === b[column - 1]) value = Math.min(value, older[column - 2] + 1);
			current[column] = value;
			if (value < rowMin) rowMin = value;
		}
		if (rowMin > max) return false;
		[older, previous, current] = [previous, current, older];
	}
	return previous[b.length] <= max;
}

/** Vocabulary words that stand for one query word, with how strongly they match. */
function variants(data: Index, word: string, isLast: boolean): Map<string, number> {
	const found = new Map<string, number>();
	const put = (term: string, weight: number) => {
		if ((found.get(term) ?? 0) < weight) found.set(term, weight);
	};
	if (data.postings.has(word)) put(word, 1);
	for (const term of data.stems.get(stem(word)) ?? []) put(term, 0.9);
	// Prefix matching: always for the word being typed, and for longer finished words.
	if ((isLast && word.length >= 1) || word.length >= 3) {
		let count = 0;
		for (let at = lowerBound(data.vocabulary, word); at < data.vocabulary.length && count < 80; at += 1) {
			const term = data.vocabulary[at];
			if (!term.startsWith(word)) break;
			if (term !== word) put(term, 0.7 + 0.25 * (word.length / term.length));
			count += 1;
		}
	}
	// Typing mistakes: when the word as typed matches nothing, or only a rare word (a typo can
	// itself appear somewhere in the guide, e.g. as an example of a typo).
	let covered = 0;
	for (const term of found.keys()) covered += data.postings.get(term)?.length ?? 0;
	if (covered < 3 && word.length >= 5) {
		const max = word.length >= 9 ? 2 : 1;
		for (const term of data.vocabulary) {
			if (Math.abs(term.length - word.length) <= max && withinEdits(word, term, max)) put(term, max === 1 ? 0.6 : 0.45);
		}
	}
	return found;
}

/** Search the guide. Words must all match when any entry has them all; otherwise the closest entries are returned (`partial`). */
export function search(query: string, limit = 40): SearchResult {
	const data = index();
	const raw = tokenize(query);
	if (!raw.length) return { hits: [], total: 0, partial: false };
	const meaningful = raw.filter((word) => !STOPWORDS.has(word));
	const words = [...new Set(meaningful.length ? meaningful : raw)];
	// The last word is still being typed unless the query ends with a space.
	const typing = /[\p{L}\p{N}]$/u.test(query);
	const perWord = words.map((word, position) => variants(data, word, typing && position === words.length - 1 && word === raw[raw.length - 1]));

	type Tally = { score: number; matched: number; terms: Set<string> };
	const tallies = new Map<number, Tally>();
	for (const found of perWord) {
		const best = new Map<number, { score: number; term: string }>();
		for (const [term, weight] of found) {
			for (const [entry, score] of data.postings.get(term) ?? []) {
				const value = weight * score;
				const current = best.get(entry);
				if (!current || value > current.score) best.set(entry, { score: value, term });
			}
		}
		for (const [entry, { score, term }] of best) {
			let tally = tallies.get(entry);
			if (!tally) {
				tally = { score: 0, matched: 0, terms: new Set() };
				tallies.set(entry, tally);
			}
			tally.score += score;
			tally.matched += 1;
			tally.terms.add(term);
		}
	}
	if (!tallies.size) return { hits: [], total: 0, partial: false };

	const phrase = words.join(" ");
	let most = 0;
	for (const tally of tallies.values()) most = Math.max(most, tally.matched);
	const partial = most < words.length;
	const needed = partial ? Math.max(1, most) : words.length;
	const hits: Hit[] = [];
	for (const [at, tally] of tallies) {
		if (tally.matched < needed) continue;
		const entry = data.entries[at];
		let score = tally.score;
		if (entry.normTitle === phrase) score += 40;
		else if (words.length > 1 && entry.normTitle.includes(phrase)) score += 25;
		if (words.length > 1 && entry.normText.includes(phrase)) score += 6;
		hits.push({ entry, score, terms: [...tally.terms] });
	}
	// Ties keep reading order (chapter order, then position in the chapter).
	hits.sort((a, b) => b.score - a.score || a.entry.order - b.entry.order);
	return { hits: hits.slice(0, limit), total: hits.length, partial };
}

/** A regex that finds the given words as whole words (one capture group, for String.split). */
export function highlighter(terms: string[]): RegExp | null {
	const words = [...new Set(terms.filter(Boolean))].sort((a, b) => b.length - a.length);
	if (!words.length) return null;
	const escaped = words.map((word) => word.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));
	return new RegExp(`(?<![\\p{L}\\p{N}])(${escaped.join("|")})(?![\\p{L}\\p{N}])`, "giu");
}

/** Split text into plain and matched parts. */
export function markParts(text: string, pattern: RegExp | null): Part[] {
	if (!pattern || !text) return [{ text, hit: false }];
	return text
		.split(pattern)
		.map((part, position) => ({ text: part, hit: position % 2 === 1 }))
		.filter((part) => part.text);
}

/** A short extract around the densest group of matched words, split into parts. */
export function snippet(text: string, terms: string[], length = 170): Part[] {
	const pattern = highlighter(terms);
	if (!text) return [];
	let start = 0;
	if (pattern) {
		const matches: Array<{ at: number; term: string }> = [];
		pattern.lastIndex = 0;
		for (let match = pattern.exec(text); match && matches.length < 300; match = pattern.exec(text)) matches.push({ at: match.index, term: match[1].toLowerCase() });
		let bestCount = 0;
		for (const candidate of matches) {
			const from = Math.max(0, candidate.at - 40);
			const distinct = new Set(matches.filter((other) => other.at >= from && other.at < from + length).map((other) => other.term)).size;
			if (distinct > bestCount) {
				bestCount = distinct;
				start = from;
			}
		}
	}
	let end = Math.min(text.length, start + length);
	if (start > 0) {
		const space = text.indexOf(" ", start);
		start = space >= 0 && space < start + 20 ? space + 1 : start;
	}
	if (end < text.length) {
		const space = text.lastIndexOf(" ", end);
		end = space > start + length / 2 ? space : end;
	}
	const body = text.slice(start, end);
	const parts = markParts(body, pattern);
	if (start > 0) parts.unshift({ text: "…", hit: false });
	if (end < text.length) parts.push({ text: "…", hit: false });
	return parts;
}

/** Search words to suggest: the first keyword of each chapter (always found). */
export function suggestions(max = 8): string[] {
	const out: string[] = [];
	for (const chapter of GUIDE.chapters) {
		const word = chapter.keywords[0];
		if (word && !out.includes(word) && chapter.id !== "using-the-guide") out.push(word);
		if (out.length >= max) break;
	}
	return out;
}
