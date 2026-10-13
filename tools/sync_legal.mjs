import { copyFile, mkdir, readFile, writeFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";

const source = new URL("../legal/", import.meta.url);
const target = new URL("../web/src/legal/", import.meta.url);
const names = ["privacy", "terms", "refund", "contact"];
await mkdir(fileURLToPath(target), { recursive: true });
for (const name of names) {
  await copyFile(new URL(`${name}.md`, source), new URL(`${name}.md`, target));
}

// The app fills the same {{NAME}} values as the website, from website/config.json (filled values only).
const config = JSON.parse(await readFile(new URL("../website/config.json", import.meta.url), "utf8"));
const known = { ...config.placeholders, PRICE_INR: config.PRICE_INR, PRICE_USD: config.PRICE_USD };
const used = new Set();
for (const name of names) {
  for (const [, key] of (await readFile(new URL(`${name}.md`, source), "utf8")).matchAll(/\{\{([A-Z0-9_]+)\}\}/g)) used.add(key);
}
const values = Object.fromEntries([...used].sort()
  .filter((key) => typeof known[key] === "string" && known[key].trim() && !known[key].includes("{{"))
  .map((key) => [key, known[key]]));
await writeFile(new URL("values.json", target), JSON.stringify(values, null, 2) + "\n");
