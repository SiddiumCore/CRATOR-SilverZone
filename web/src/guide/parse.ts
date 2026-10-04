/**
 * Parser for the guide's Markdown subset (the contract in
 * Knowledge/CRATOR/04_Runbooks/In-app Guide Authoring.md): front
 * matter, `##`/`###` sections with `{#id}`, keywords comments, paragraphs,
 * bold/italic/code, links, lists (one nested level), pipe tables, key caps
 * `[[Ctrl+S]]`, callouts `> [!TIP]` and screenshots `![caption](shot:id)`.
 *
 * Pure functions without React: the page renders the tree, the search indexes
 * its text, the dev check walks it. It never throws on odd input; anything it
 * does not recognise stays plain text (React escapes it when rendering).
 */

export type Inline =
	| { t: "text"; v: string }
	| { t: "strong"; c: Inline[] }
	| { t: "em"; c: Inline[] }
	| { t: "code"; v: string }
	| { t: "keys"; keys: string[] }
	| { t: "link"; href: string; c: Inline[] }
	| { t: "image"; src: string; alt: string }
	| { t: "br" };

export type CalloutKind = "tip" | "note" | "warning" | "example";
export type Align = "left" | "center" | "right" | null;
export type ListItem = { c: Inline[]; children: Block[] };

export type Block =
	| { t: "p"; c: Inline[]; line: number }
	| { t: "heading"; level: number; title: string; c: Inline[]; id: string | null; line: number }
	| { t: "list"; ordered: boolean; start: number; items: ListItem[]; line: number }
	| { t: "table"; align: Align[]; head: Inline[][]; rows: Inline[][][]; line: number }
	| { t: "callout"; kind: CalloutKind; c: Block[]; line: number }
	| { t: "quote"; c: Block[]; line: number }
	| { t: "figure"; src: string; alt: string; caption: Inline[]; line: number }
	| { t: "code"; v: string; line: number }
	| { t: "hr"; line: number }
	| { t: "keywords"; words: string[]; line: number };

export type Topic = {
	id: string;
	title: string;
	c: Inline[];
	keywords: string[];
	blocks: Block[];
	line: number;
	/** The heading had no `{#id}`; the id was made from the title. */
	autoId: boolean;
};
export type Section = Topic & { subs: Topic[] };

export type Problem = { line: number; message: string };

export type Chapter = {
	id: string;
	title: string;
	icon: string;
	summary: string;
	keywords: string[];
	file: string;
	order: number;
	/** Blocks before the first `##`. */
	intro: Block[];
	sections: Section[];
	/** Notes for the dev-only content check (never shown to users). */
	problems: Problem[];
};

// ------------------------------------------------------------------ inline

const ESCAPABLE = "\\`*_{}[]()#+-.!|>~<\"'";
const ENTITIES: Record<string, string> = {
	amp: "&",
	lt: "<",
	gt: ">",
	quot: '"',
	apos: "'",
	nbsp: "\u00a0",
	mdash: "\u2014",
	ndash: "\u2013",
	hellip: "\u2026",
	times: "\u00d7",
	rarr: "\u2192",
	larr: "\u2190",
	uarr: "\u2191",
	darr: "\u2193",
	middot: "\u00b7",
	bull: "\u2022",
	deg: "\u00b0",
	copy: "\u00a9",
	lsquo: "\u2018",
	rsquo: "\u2019",
	ldquo: "\u201c",
	rdquo: "\u201d",
};

function decodeEntities(text: string): string {
	if (!text.includes("&")) return text;
	return text.replace(/&(#\d{1,7}|#x[0-9a-f]{1,6}|[a-z]{2,8});/gi, (whole, name: string) => {
		if (name[0] === "#") {
			const code = name[1] === "x" || name[1] === "X" ? parseInt(name.slice(2), 16) : parseInt(name.slice(1), 10);
			return code > 0 && code <= 0x10ffff ? String.fromCodePoint(code) : whole;
		}
		return ENTITIES[name.toLowerCase()] ?? whole;
	});
}

/** Index of the closing backtick run of exactly `run` backticks, or -1. */
function findCodeClose(src: string, from: number, run: number): number {
	let at = from;
	while (at < src.length) {
		const next = src.indexOf("`", at);
		if (next < 0) return -1;
		let length = 1;
		while (src[next + length] === "`") length += 1;
		if (length === run) return next;
		at = next + length;
	}
	return -1;
}

/** Split `Ctrl+Shift+S` into keys; a lone or trailing "+" is the plus key itself (`Ctrl++`). */
export function splitKeys(raw: string): string[] {
	const source = raw.trim();
	if (source === "+") return ["+"];
	const parts: string[] = [];
	let current = "";
	for (const char of source) {
		if (char === "+" && current.trim() !== "") {
			parts.push(current.trim());
			current = "";
		} else current += char;
	}
	if (current.trim() !== "") parts.push(current.trim());
	return parts.length ? parts : [source];
}

/** `[label](target)` starting at `start` (the "["), or null when it is not a complete link. */
function readLink(src: string, start: number): { label: string; href: string; end: number } | null {
	let depth = 0;
	let at = start;
	for (; at < src.length; at += 1) {
		const char = src[at];
		if (char === "\\") {
			at += 1;
			continue;
		}
		if (char === "`") {
			let run = 1;
			while (src[at + run] === "`") run += 1;
			const close = findCodeClose(src, at + run, run);
			at = close >= 0 ? close + run - 1 : at + run - 1;
			continue;
		}
		if (char === "[") depth += 1;
		else if (char === "]") {
			depth -= 1;
			if (depth === 0) break;
		}
	}
	if (at >= src.length || src[at + 1] !== "(") return null;
	const labelEnd = at;
	let close = at + 2;
	let parens = 1;
	for (; close < src.length; close += 1) {
		const char = src[close];
		if (char === "\\") {
			close += 1;
			continue;
		}
		if (char === "(") parens += 1;
		else if (char === ")") {
			parens -= 1;
			if (parens === 0) break;
		}
	}
	if (close >= src.length) return null;
	let target = src.slice(labelEnd + 2, close).trim();
	const titled = /^(\S+)\s+(?:"[^"]*"|'[^']*'|\([^)]*\))$/.exec(target);
	if (titled) target = titled[1];
	if (target.startsWith("<") && target.endsWith(">")) target = target.slice(1, -1).trim();
	if (!target || /\s/.test(target)) return null;
	return { label: src.slice(start + 1, labelEnd), href: target, end: close + 1 };
}

/** Position of `delim` from `from`, skipping escapes and code spans; -1 when absent. */
function findDelim(src: string, from: number, delim: string): number {
	for (let at = from; at < src.length; at += 1) {
		const char = src[at];
		if (char === "\\") {
			at += 1;
			continue;
		}
		if (char === "`") {
			let run = 1;
			while (src[at + run] === "`") run += 1;
			const close = findCodeClose(src, at + run, run);
			at = close >= 0 ? close + run - 1 : at + run - 1;
			continue;
		}
		if (src.startsWith(delim, at)) return at;
	}
	return -1;
}

const WORD = /[A-Za-z0-9]/;

function readEmphasis(src: string, start: number, depth: number): { node: Inline; end: number } | null {
	const char = src[start];
	const double = src[start + 1] === char;
	// Underscores inside words (file_name_here) are plain text.
	if (char === "_" && start > 0 && WORD.test(src[start - 1])) return null;
	// ***bold italic***
	const triple = char.repeat(3);
	if (src.startsWith(triple, start) && start + 3 < src.length && !/\s/.test(src[start + 3])) {
		const close = findDelim(src, start + 3, triple);
		if (close > start + 3 && !/\s/.test(src[close - 1]) && !(char === "_" && WORD.test(src[close + 3] ?? " "))) {
			const inner = src.slice(start + 3, close);
			const children: Inline[] = depth < 6 ? parseInline(inner, depth + 1) : [{ t: "text", v: inner }];
			return { node: { t: "strong", c: [{ t: "em", c: children }] }, end: close + 3 };
		}
	}
	const delim = double ? char + char : char;
	const open = start + delim.length;
	if (open >= src.length || /\s/.test(src[open])) return null;
	let at = open;
	while (at < src.length) {
		const found = findDelim(src, at, delim);
		if (found < 0) return null;
		if (found > open && !/\s/.test(src[found - 1])) {
			if (char === "_" && WORD.test(src[found + delim.length] ?? " ")) {
				at = found + delim.length;
				continue;
			}
			// A "**" inside single emphasis belongs to a nested bold: step over it.
			if (!double && src[found + 1] === char) {
				at = found + 2;
				continue;
			}
			const inner = src.slice(open, found);
			const children: Inline[] = depth < 6 ? parseInline(inner, depth + 1) : [{ t: "text", v: inner }];
			return { node: double ? { t: "strong", c: children } : { t: "em", c: children }, end: found + delim.length };
		}
		at = found + delim.length;
	}
	return null;
}

/** Inline Markdown to nodes. Lines joined with "\n" become spaces (two trailing spaces or "\" = line break). */
export function parseInline(src: string, depth = 0): Inline[] {
	const out: Inline[] = [];
	let text = "";
	const flush = () => {
		if (text) out.push({ t: "text", v: decodeEntities(text) });
		text = "";
	};
	let at = 0;
	while (at < src.length) {
		const char = src[at];
		if (char === "\n") {
			if (text.endsWith("  ")) {
				text = text.replace(/ +$/, "");
				flush();
				out.push({ t: "br" });
			} else text = text.replace(/ +$/, "") + " ";
			at += 1;
			continue;
		}
		if (char === "\\") {
			if (src[at + 1] === "\n") {
				flush();
				out.push({ t: "br" });
				at += 2;
				continue;
			}
			if (at + 1 < src.length && ESCAPABLE.includes(src[at + 1])) {
				text += src[at + 1];
				at += 2;
				continue;
			}
		}
		if (char === "`") {
			let run = 1;
			while (src[at + run] === "`") run += 1;
			const close = findCodeClose(src, at + run, run);
			if (close >= 0) {
				let code = src.slice(at + run, close).replace(/\n/g, " ");
				if (code.length > 2 && code.startsWith(" ") && code.endsWith(" ") && code.trim()) code = code.slice(1, -1);
				flush();
				out.push({ t: "code", v: code });
				at = close + run;
				continue;
			}
			text += src.slice(at, at + run);
			at += run;
			continue;
		}
		if (char === "[" && src[at + 1] === "[") {
			const close = src.indexOf("]]", at + 2);
			if (close >= 0) {
				// [[]]] is the "]" key.
				const isBracketKey = close === at + 2 && src[close + 2] === "]";
				const inner = isBracketKey ? "]" : src.slice(at + 2, close);
				if (inner.trim() && inner.length <= 48 && !inner.includes("](") && !inner.includes("\n")) {
					flush();
					out.push({ t: "keys", keys: splitKeys(inner) });
					at = close + (isBracketKey ? 3 : 2);
					continue;
				}
			}
		}
		if (char === "!" && src[at + 1] === "[") {
			const link = readLink(src, at + 1);
			if (link) {
				flush();
				out.push({ t: "image", src: link.href, alt: inlineText(parseInline(link.label, depth + 1)) });
				at = link.end;
				continue;
			}
		}
		if (char === "[") {
			const link = readLink(src, at);
			if (link) {
				flush();
				out.push({ t: "link", href: link.href, c: depth < 6 ? parseInline(link.label, depth + 1) : [{ t: "text", v: link.label }] });
				at = link.end;
				continue;
			}
		}
		if (char === "*" || char === "_") {
			const emphasis = readEmphasis(src, at, depth);
			if (emphasis) {
				flush();
				out.push(emphasis.node);
				at = emphasis.end;
				continue;
			}
			// An unmatched run stays as typed (do not try every star of "***" again).
			let run = 1;
			while (src[at + run] === char) run += 1;
			text += src.slice(at, at + run);
			at += run;
			continue;
		}
		text += char;
		at += 1;
	}
	flush();
	return out;
}

/** Plain text of inline nodes (search, alt text, navigation labels). */
export function inlineText(nodes: Inline[]): string {
	let out = "";
	for (const node of nodes) {
		if (node.t === "text" || node.t === "code") out += node.v;
		else if (node.t === "keys") out += node.keys.join("+");
		else if (node.t === "image") out += node.alt;
		else if (node.t === "br") out += " ";
		else out += inlineText(node.c);
	}
	return out;
}

// ------------------------------------------------------------------- blocks

const RE_HEADING = /^ {0,3}(#{1,6})(?:[ \t]+(.*?))?[ \t]*$/;
const RE_ID = /[ \t]*\{[ \t]*#([^}\s]+)[ \t]*\}[ \t]*$/;
const RE_FENCE = /^( {0,3})(`{3,}|~{3,})(.*)$/;
const RE_HR = /^ {0,3}([-*_])(?:[ \t]*\1){2,}[ \t]*$/;
const RE_QUOTE = /^ {0,3}>/;
const RE_ITEM = /^( *)([-*+]|\d{1,9}[.)])(?:[ \t]+(.*))?$/;
const RE_DELIM_ROW = /^ *\|? *:?-+:? *(?:\| *:?-+:? *)*\|? *$/;
const RE_COMMENT = /^ {0,3}<!--/;
const RE_HTML = /^ {0,3}<\/?[A-Za-z][^>]*>/;
const MAX_DEPTH = 6;

type Context = { problems: Problem[]; depth: number };

function leadingSpaces(line: string): number {
	let count = 0;
	while (line[count] === " ") count += 1;
	return count;
}

function isHeading(line: string): boolean {
	const match = RE_HEADING.exec(line);
	return Boolean(match && match[2] && match[2].trim());
}

function isFigureLine(line: string): boolean {
	const trimmed = line.trim();
	if (!trimmed.startsWith("![")) return false;
	const link = readLink(trimmed, 1);
	return Boolean(link && link.end === trimmed.length);
}

function isTableStart(lines: string[], index: number): boolean {
	const next = lines[index + 1];
	return lines[index].includes("|") && next !== undefined && next.includes("|") && next.includes("-") && RE_DELIM_ROW.test(next);
}

/** Does this line start a block that ends a running paragraph? */
function interrupts(lines: string[], index: number): boolean {
	const line = lines[index];
	return isHeading(line) || RE_FENCE.test(line) || RE_HR.test(line) || RE_QUOTE.test(line) || RE_COMMENT.test(line) || RE_ITEM.test(line) || isFigureLine(line) || isTableStart(lines, index);
}

function splitRow(line: string): string[] {
	let source = line.trim();
	if (source.startsWith("|")) source = source.slice(1);
	if (source.endsWith("|") && !source.endsWith("\\|")) source = source.slice(0, -1);
	const cells: string[] = [];
	let current = "";
	for (let at = 0; at < source.length; at += 1) {
		const char = source[at];
		if (char === "\\" && source[at + 1] === "|") {
			current += "\\|";
			at += 1;
			continue;
		}
		if (char === "`") {
			let run = 1;
			while (source[at + run] === "`") run += 1;
			const close = findCodeClose(source, at + run, run);
			if (close >= 0) {
				// GitHub writes a pipe inside code in a table as "\|": show it as "|".
				current += source.slice(at, close + run).replace(/\\\|/g, "|");
				at = close + run - 1;
			} else {
				current += source.slice(at, at + run);
				at += run - 1;
			}
			continue;
		}
		if (char === "[" && source[at + 1] === "[") {
			const close = source.indexOf("]]", at + 2);
			if (close >= 0 && close - at <= 52) {
				current += source.slice(at, close + 2);
				at = close + 1;
				continue;
			}
		}
		if (char === "|") {
			cells.push(current.trim());
			current = "";
			continue;
		}
		current += char;
	}
	cells.push(current.trim());
	return cells;
}

function alignOf(cell: string | undefined): Align {
	const value = (cell ?? "").trim();
	const left = value.startsWith(":");
	const right = value.endsWith(":");
	return left && right ? "center" : right ? "right" : left ? "left" : null;
}

function calloutKind(raw: string, line: number, context: Context): CalloutKind {
	const name = raw.toUpperCase();
	if (name === "TIP") return "tip";
	if (name === "NOTE") return "note";
	if (name === "WARNING") return "warning";
	if (name === "EXAMPLE") return "example";
	context.problems.push({ line, message: `Unknown callout [!${raw}] (use TIP, NOTE, WARNING or EXAMPLE); shown as a note` });
	return name === "CAUTION" || name === "DANGER" || name === "IMPORTANT" ? "warning" : "note";
}

/** Split "a, b, [c]" or "[a, 'b']" into words. */
export function splitList(raw: string): string[] {
	return raw
		.trim()
		.replace(/^\[/, "")
		.replace(/\]$/, "")
		.split(",")
		.map((item) => item.trim().replace(/^["']|["']$/g, "").trim())
		.filter(Boolean);
}

function nested(lines: string[], base: number, context: Context): Block[] {
	if (context.depth >= MAX_DEPTH) {
		const text = lines.join(" ").trim();
		return text ? [{ t: "p", c: [{ t: "text", v: text }], line: base }] : [];
	}
	context.depth += 1;
	try {
		return parseBlocks(lines, base, context);
	} finally {
		context.depth -= 1;
	}
}

function parseList(lines: string[], start: number, base: number, context: Context): { block: Block; next: number } {
	const first = RE_ITEM.exec(lines[start]) as RegExpExecArray;
	const indent = first[1].length;
	const ordered = /\d/.test(first[2]);
	const items: ListItem[] = [];
	let index = start;
	while (index < lines.length) {
		const match = RE_ITEM.exec(lines[index]);
		if (!match || RE_HR.test(lines[index])) break;
		const own = match[1].length;
		if (Math.abs(own - indent) > 1 || /\d/.test(match[2]) !== ordered) break;
		const contentColumn = own + match[2].length + 1;
		const lead: string[] = [match[3] ?? ""];
		const child: string[] = [];
		let blank = false;
		let next = index + 1;
		while (next < lines.length) {
			const line = lines[next];
			if (!line.trim()) {
				blank = true;
				child.push("");
				next += 1;
				continue;
			}
			const spaces = leadingSpaces(line);
			if (spaces >= own + 2) {
				const dedented = line.slice(Math.min(spaces, contentColumn));
				if (!blank && child.length === 0 && !interrupts([dedented], 0)) lead.push(dedented.trim());
				else child.push(dedented);
				next += 1;
				continue;
			}
			// A lazy continuation line of the item's first paragraph.
			if (!blank && child.length === 0 && !interrupts(lines, next)) {
				lead.push(line.trim());
				next += 1;
				continue;
			}
			break;
		}
		while (child.length && !child[child.length - 1].trim()) child.pop();
		items.push({ c: parseInline(lead.join("\n")), children: child.length ? nested(child, base + index + 1, context) : [] });
		index = next;
	}
	return { block: { t: "list", ordered, start: ordered ? parseInt(first[2], 10) || 1 : 1, items, line: base + start }, next: index };
}

/** Block Markdown to nodes. `base` is the file line number of `lines[0]` (for dev messages). */
export function parseBlocks(lines: string[], base: number, context: Context): Block[] {
	const out: Block[] = [];
	let index = 0;
	while (index < lines.length) {
		const line = lines[index];
		const at = base + index;
		if (!line.trim()) {
			index += 1;
			continue;
		}

		if (RE_COMMENT.test(line)) {
			let end = index;
			let body = line.slice(line.indexOf("<!--") + 4);
			while (!body.includes("-->") && end + 1 < lines.length) {
				end += 1;
				body += "\n" + lines[end];
			}
			const close = body.indexOf("-->");
			const inner = close >= 0 ? body.slice(0, close) : body;
			const keywords = /^\s*keywords\s*:([\s\S]*)$/i.exec(inner);
			if (keywords) out.push({ t: "keywords", words: splitList(keywords[1].replace(/\n/g, " ")), line: at });
			if (close < 0) context.problems.push({ line: at, message: "Comment is not closed (missing -->)" });
			else if (body.slice(close + 3).trim()) context.problems.push({ line: base + end, message: "Text after a comment on the same line is not shown" });
			index = end + 1;
			continue;
		}

		const fence = RE_FENCE.exec(line);
		if (fence) {
			const mark = fence[2];
			const body: string[] = [];
			let next = index + 1;
			const closes = (candidate: string) => {
				const trimmed = candidate.trim();
				return leadingSpaces(candidate) <= 3 && trimmed.length >= mark.length && [...trimmed].every((char) => char === mark[0]);
			};
			while (next < lines.length && !closes(lines[next])) {
				body.push(lines[next].slice(Math.min(fence[1].length, leadingSpaces(lines[next]))));
				next += 1;
			}
			out.push({ t: "code", v: body.join("\n"), line: at });
			index = next + 1;
			continue;
		}

		const heading = RE_HEADING.exec(line);
		if (heading && heading[2] && heading[2].trim()) {
			let text = heading[2].replace(/[ \t]+#+[ \t]*$/, "").trim();
			let id: string | null = null;
			const idMatch = RE_ID.exec(text);
			if (idMatch) {
				id = idMatch[1];
				text = text.slice(0, idMatch.index).trim();
			}
			const inline = parseInline(text);
			out.push({ t: "heading", level: heading[1].length, title: inlineText(inline).trim(), c: inline, id, line: at });
			index += 1;
			continue;
		}

		if (RE_HR.test(line)) {
			out.push({ t: "hr", line: at });
			index += 1;
			continue;
		}

		if (RE_QUOTE.test(line)) {
			const body: string[] = [];
			let next = index;
			while (next < lines.length && RE_QUOTE.test(lines[next])) {
				body.push(lines[next].replace(/^ {0,3}> ?/, ""));
				next += 1;
			}
			const marker = /^\s*\[!([A-Za-z]+)\][ \t]*(.*)$/.exec(body[0] ?? "");
			if (marker) {
				const kind = calloutKind(marker[1], at, context);
				const rest = marker[2].trim() ? [marker[2], ...body.slice(1)] : body.slice(1);
				out.push({ t: "callout", kind, c: nested(rest, marker[2].trim() ? at : at + 1, context), line: at });
			} else {
				out.push({ t: "quote", c: nested(body, at, context), line: at });
			}
			index = next;
			continue;
		}

		if (isTableStart(lines, index)) {
			const head = splitRow(line);
			const delimiters = splitRow(lines[index + 1]);
			const columns = head.length;
			const rows: Inline[][][] = [];
			let next = index + 2;
			while (next < lines.length && lines[next].trim() && lines[next].includes("|")) {
				const cells = splitRow(lines[next]);
				if (cells.length > columns && cells.slice(columns).some(Boolean)) context.problems.push({ line: base + next, message: `Table row has ${cells.length} cells but the header has ${columns}; the extra cells are not shown` });
				rows.push(Array.from({ length: columns }, (_, column) => parseInline(cells[column] ?? "")));
				next += 1;
			}
			out.push({ t: "table", align: Array.from({ length: columns }, (_, column) => alignOf(delimiters[column])), head: head.map((cell) => parseInline(cell)), rows, line: at });
			index = next;
			continue;
		}

		if (RE_ITEM.test(line)) {
			const list = parseList(lines, index, base, context);
			out.push(list.block);
			index = Math.max(list.next, index + 1);
			continue;
		}

		if (isFigureLine(line)) {
			const trimmed = line.trim();
			const link = readLink(trimmed, 1) as { label: string; href: string };
			const caption = parseInline(link.label);
			out.push({ t: "figure", src: link.href, alt: inlineText(caption).trim(), caption, line: at });
			index += 1;
			continue;
		}

		if (RE_HTML.test(line)) context.problems.push({ line: at, message: "Raw HTML is not supported; it is shown as text" });
		// Only the indentation is dropped: two trailing spaces mark a line break.
		const paragraph: string[] = [line.replace(/^\s+/, "")];
		let next = index + 1;
		while (next < lines.length && lines[next].trim() && !interrupts(lines, next)) {
			paragraph.push(lines[next].replace(/^\s+/, ""));
			next += 1;
		}
		out.push({ t: "p", c: parseInline(paragraph.join("\n")), line: at });
		index = next;
	}
	return out;
}

// --------------------------------------------------------------- chapters

function expandTabs(line: string): string {
	const match = /^[ \t]+/.exec(line);
	if (!match || !match[0].includes("\t")) return line;
	let width = 0;
	for (const char of match[0]) width = char === "\t" ? width + 4 - (width % 4) : width + 1;
	return " ".repeat(width) + line.slice(match[0].length);
}

function unquote(value: string): string {
	const trimmed = value.trim();
	if (trimmed.length >= 2 && (trimmed[0] === '"' || trimmed[0] === "'") && trimmed[trimmed.length - 1] === trimmed[0]) return trimmed.slice(1, -1);
	return trimmed;
}

/** YAML-like `key: value` lines; " #" starts a comment as in YAML (outside quotes). */
function frontValue(raw: string): string {
	const trimmed = raw.trim();
	if (trimmed[0] === '"' || trimmed[0] === "'") {
		const close = trimmed.indexOf(trimmed[0], 1);
		if (close > 0) return trimmed.slice(1, close);
	}
	return trimmed.replace(/(^|\s)#.*$/, "").trim();
}

function readFrontMatter(lines: string[], problems: Problem[]): { meta: Record<string, string | string[]>; bodyStart: number } {
	if (lines[0]?.trim() !== "---") {
		problems.push({ line: 1, message: "Front matter (--- id, title, icon, summary, keywords ---) is missing" });
		return { meta: {}, bodyStart: 0 };
	}
	let end = -1;
	for (let index = 1; index < lines.length; index += 1) {
		const trimmed = lines[index].trim();
		if (trimmed === "---" || trimmed === "...") {
			end = index;
			break;
		}
	}
	if (end < 0) {
		problems.push({ line: 1, message: "Front matter is not closed with ---" });
		return { meta: {}, bodyStart: 0 };
	}
	const meta: Record<string, string | string[]> = {};
	let lastKey: string | null = null;
	for (let index = 1; index < end; index += 1) {
		const line = lines[index];
		if (!line.trim() || line.trim().startsWith("#")) continue;
		const pair = /^([A-Za-z_][\w-]*)\s*:(.*)$/.exec(line);
		if (pair) {
			lastKey = pair[1].toLowerCase();
			const value = frontValue(pair[2]);
			meta[lastKey] = value === ">" || value === "|" || value === ">-" || value === "|-" ? "" : value;
			continue;
		}
		const item = /^\s*-\s+(.*)$/.exec(line);
		if (item && lastKey) {
			const current = meta[lastKey];
			meta[lastKey] = [...(Array.isArray(current) ? current : current ? [current] : []), unquote(frontValue(item[1]))];
			continue;
		}
		if (lastKey && /^\s/.test(line) && typeof meta[lastKey] === "string") {
			meta[lastKey] = `${meta[lastKey]} ${line.trim()}`.trim();
			continue;
		}
		problems.push({ line: index + 1, message: `Front matter line not understood: ${line.trim()}` });
	}
	return { meta, bodyStart: end + 1 };
}

export function slugify(text: string): string {
	return text
		.toLowerCase()
		.normalize("NFD")
		.replace(/[\u0300-\u036f]/g, "")
		.replace(/[^a-z0-9]+/g, "-")
		.replace(/^-+|-+$/g, "")
		.slice(0, 60);
}

function baseName(file: string): string {
	return file.split(/[\\/]/).pop() ?? file;
}

/** One chapter file to its tree. Never throws: a broken file becomes a chapter with whatever could be read. */
export function parseChapter(raw: string, file: string): Chapter {
	const problems: Problem[] = [];
	const lines = String(raw ?? "")
		.replace(/^\uFEFF/, "")
		.replace(/\r\n?/g, "\n")
		.split("\n")
		.map(expandTabs);
	const { meta, bodyStart } = readFrontMatter(lines, problems);
	const name = baseName(file);
	const fileId = /^\d+[-_ ]?(.+?)\.md$/i.exec(name)?.[1] ?? name.replace(/\.md$/i, "");
	const order = parseInt(/^(\d+)/.exec(name)?.[1] ?? "9999", 10);
	const text = (key: string) => {
		const value = meta[key];
		return Array.isArray(value) ? value.join(" ") : unquote(value ?? "");
	};
	const id = text("id") || slugify(fileId);
	if (!text("id")) problems.push({ line: 1, message: `Front matter has no id; using "${id}"` });
	else if (text("id") !== fileId) problems.push({ line: 1, message: `Front matter id "${text("id")}" differs from the file name "${name}"` });
	if (!/^[a-z0-9-]+$/.test(id)) problems.push({ line: 1, message: `Chapter id "${id}" should use only a-z, 0-9 and "-"` });
	const title = text("title") || fileId.replace(/-/g, " ").replace(/^./, (char) => char.toUpperCase());
	if (!text("title")) problems.push({ line: 1, message: "Front matter has no title" });
	if (!text("summary")) problems.push({ line: 1, message: "Front matter has no summary" });
	const rawKeywords = meta.keywords;
	const keywords = Array.isArray(rawKeywords) ? rawKeywords.flatMap((item) => splitList(item)) : splitList(rawKeywords ?? "");

	const context: Context = { problems, depth: 0 };
	let blocks: Block[] = [];
	try {
		blocks = parseBlocks(lines.slice(bodyStart), bodyStart + 1, context);
	} catch (error) {
		// Defensive: the parser is written not to throw; if it ever does, show the text as it is.
		problems.push({ line: bodyStart + 1, message: `Could not read this chapter: ${String(error)}` });
		blocks = [{ t: "code", v: lines.slice(bodyStart).join("\n"), line: bodyStart + 1 }];
	}

	const intro: Block[] = [];
	const sections: Section[] = [];
	const used = new Set<string>();
	let section: Section | null = null;
	let sub: Topic | null = null;
	for (const block of blocks) {
		if (block.t === "heading" && block.level <= 3) {
			if (block.level === 1) problems.push({ line: block.line, message: `"# ${block.title}": use ## for sections (the title comes from the front matter)` });
			const asSection = block.level <= 2 || !section;
			if (block.level === 3 && !section) problems.push({ line: block.line, message: `"### ${block.title}" comes before any ## section; shown as a section` });
			if (!block.id) problems.push({ line: block.line, message: `"${"#".repeat(block.level)} ${block.title}" has no {#id}` });
			let topicId = block.id ?? `${id}-${slugify(block.title) || "section"}`;
			if (!block.id) {
				const stem = topicId;
				for (let suffix = 2; used.has(topicId); suffix += 1) topicId = `${stem}-${suffix}`;
			}
			used.add(topicId);
			const topic: Topic = { id: topicId, title: block.title, c: block.c, keywords: [], blocks: [], line: block.line, autoId: !block.id };
			if (asSection) {
				section = { ...topic, subs: [] };
				sections.push(section);
				sub = null;
			} else {
				sub = topic;
				(section as Section).subs.push(sub);
			}
			continue;
		}
		if (block.t === "keywords") {
			(sub ?? section)?.keywords.push(...block.words);
			if (!sub && !section) keywords.push(...block.words);
			continue;
		}
		(sub ? sub.blocks : section ? section.blocks : intro).push(block);
	}

	return { id, title, icon: text("icon"), summary: text("summary"), keywords, file: name, order, intro, sections, problems };
}

// ------------------------------------------------------------------ walking

/** All blocks of a chapter in reading order. */
export function chapterBlocks(chapter: Chapter): Block[] {
	return [...chapter.intro, ...chapter.sections.flatMap((section) => [...section.blocks, ...section.subs.flatMap((sub) => sub.blocks)])];
}

/** Visit every block and every inline node (lists, tables, callouts included). */
export function walk(blocks: Block[], onBlock: (block: Block) => void, onInline?: (node: Inline, block: Block) => void) {
	const visitInlines = (nodes: Inline[], owner: Block) => {
		if (!onInline) return;
		for (const node of nodes) {
			onInline(node, owner);
			if (node.t === "strong" || node.t === "em" || node.t === "link") visitInlines(node.c, owner);
		}
	};
	for (const block of blocks) {
		onBlock(block);
		switch (block.t) {
			case "p":
				visitInlines(block.c, block);
				break;
			case "heading":
				visitInlines(block.c, block);
				break;
			case "figure":
				visitInlines(block.caption, block);
				break;
			case "list":
				for (const item of block.items) {
					visitInlines(item.c, block);
					walk(item.children, onBlock, onInline);
				}
				break;
			case "table":
				for (const cell of block.head) visitInlines(cell, block);
				for (const row of block.rows) for (const cell of row) visitInlines(cell, block);
				break;
			case "callout":
			case "quote":
				walk(block.c, onBlock, onInline);
				break;
			default:
				break;
		}
	}
}

/** Plain text of blocks, for the search index and snippets. */
export function blocksText(blocks: Block[]): string {
	const parts: string[] = [];
	const add = (value: string) => {
		const trimmed = value.replace(/\s+/g, " ").trim();
		if (trimmed) parts.push(trimmed);
	};
	for (const block of blocks) {
		switch (block.t) {
			case "p":
				add(inlineText(block.c));
				break;
			case "heading":
				add(block.title);
				break;
			case "figure":
				add(block.alt);
				break;
			case "code":
				add(block.v);
				break;
			case "list":
				for (const item of block.items) {
					add(inlineText(item.c));
					add(blocksText(item.children));
				}
				break;
			case "table":
				add(block.head.map(inlineText).join(" · "));
				for (const row of block.rows) add(row.map(inlineText).join(" · "));
				break;
			case "callout":
			case "quote":
				add(blocksText(block.c));
				break;
			default:
				break;
		}
	}
	return parts.join(" ");
}
