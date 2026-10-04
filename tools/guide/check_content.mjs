// Runs the in-app Guide's development content check (web/src/guide/checks.ts)
// without starting the dev server: every chapter in web/src/guide/content is
// parsed with the real parser (parse.ts) and checked against the screenshots in
// web/src/guide/shots. Same messages as the browser console in `npm run dev`.
//
//   node tools/guide/check_content.mjs        (needs `npm ci` in web/ once: uses web's esbuild)
//   node tools/guide/check_content.mjs --content <dir> --shots <dir>   (check a draft copy)
//
// Exit code 0 = no problems and no missing screenshot, 1 = problems listed.

import { createRequire } from "node:module";
import { existsSync, readdirSync, readFileSync, unlinkSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import { tmpdir } from "node:os";

const REPO = resolve(dirname(fileURLToPath(import.meta.url)), "..", "..");
const WEB = join(REPO, "web");
const GUIDE = join(WEB, "src", "guide");

function option(name, fallback) {
	const index = process.argv.indexOf(name);
	return index > 0 && process.argv[index + 1] ? resolve(process.argv[index + 1]) : fallback;
}

const require = createRequire(join(WEB, "package.json"));
let esbuild;
try {
	esbuild = require("esbuild");
} catch {
	console.error("esbuild was not found: run `npm ci` in web/ first.");
	process.exit(2);
}

// The icon names a chapter may use (GUIDE_ICON_NAMES in content.ts).
const contentTs = readFileSync(join(GUIDE, "content.ts"), "utf8");
const iconMatch = /GUIDE_ICON_NAMES\s*=\s*\[([^\]]*)\]/.exec(contentTs);
if (!iconMatch) {
	console.error("GUIDE_ICON_NAMES not found in web/src/guide/content.ts");
	process.exit(2);
}
const icons = [...iconMatch[1].matchAll(/"([^"]+)"/g)].map((match) => match[1]);

// Bundle parse.ts + checks.ts for Node (checks.ts only imports types from content.ts).
const out = join(tmpdir(), `crator-guide-check-${process.pid}.mjs`);
await esbuild.build({
	stdin: {
		contents: `export { parseChapter } from "./parse"; export { checkGuide } from "./checks";`,
		resolveDir: GUIDE,
		loader: "ts",
	},
	bundle: true,
	platform: "node",
	format: "esm",
	outfile: out,
	logLevel: "warning",
});
let parseChapter, checkGuide;
try {
	({ parseChapter, checkGuide } = await import(pathToFileURL(out).href));
} finally {
	unlinkSync(out);
}

// The same Guide object content.ts builds (chapters sorted by file-name order).
const contentDir = option("--content", join(GUIDE, "content"));
const chapters = readdirSync(contentDir)
	.filter((name) => name.endsWith(".md"))
	.map((name) => parseChapter(readFileSync(join(contentDir, name), "utf8"), `./content/${name}`))
	.sort((a, b) => a.order - b.order || a.file.localeCompare(b.file));
const byId = new Map();
const duplicates = [];
const add = (id, place, line) => {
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
const shotsDir = option("--shots", join(GUIDE, "shots"));
const shots = new Map(
	(existsSync(shotsDir) ? readdirSync(shotsDir) : [])
		.filter((name) => /\.(webp|png|jpg)$/i.test(name))
		.map((name) => [name.replace(/\.(webp|png|jpg)$/i, ""), name]),
);

let reported = 0;
const warn = console.warn;
const info = console.info;
console.warn = (...args) => {
	reported += 1;
	warn(...args);
};
console.info = (...args) => {
	reported += 1;
	info(...args);
};
checkGuide({ chapters, byId, shots, duplicates }, icons);
console.warn = warn;
console.info = info;
console.log(`${chapters.length} chapters, ${byId.size} ids, ${shots.size} screenshots: ${reported ? "see the problems above" : "no problems"}`);
process.exit(reported ? 1 : 0);
