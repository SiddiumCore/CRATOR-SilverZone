import { copyFile, mkdir } from "node:fs/promises";
import { fileURLToPath } from "node:url";

const source = new URL("../legal/", import.meta.url);
const target = new URL("../web/src/legal/", import.meta.url);
await mkdir(fileURLToPath(target), { recursive: true });
for (const name of ["privacy", "terms", "refund", "contact"]) {
  await copyFile(new URL(`${name}.md`, source), new URL(`${name}.md`, target));
}
