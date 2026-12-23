import { build } from "esbuild";
import { mkdir } from "node:fs/promises";
import { spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";

const root = fileURLToPath(new URL("../", import.meta.url));
const output = fileURLToPath(new URL("../node_modules/.cache/reading-tests.mjs", import.meta.url));
const layerOutput = fileURLToPath(new URL("../node_modules/.cache/layer-order-tests.mjs", import.meta.url));
const virtualOutput = fileURLToPath(new URL("../node_modules/.cache/virtual-rows-tests.mjs", import.meta.url));
const batchOutput = fileURLToPath(new URL("../node_modules/.cache/ai-batch-tests.mjs", import.meta.url));
const columnsOutput = fileURLToPath(new URL("../node_modules/.cache/result-columns-tests.mjs", import.meta.url));
const renamedOutput = fileURLToPath(new URL("../node_modules/.cache/renamed-columns-tests.mjs", import.meta.url));
const correctionOutput = fileURLToPath(new URL("../node_modules/.cache/correction-note-tests.mjs", import.meta.url));
const fileColumnsOutput = fileURLToPath(new URL("../node_modules/.cache/file-columns-tests.mjs", import.meta.url));
const largeRunsOutput = fileURLToPath(new URL("../node_modules/.cache/large-runs-tests.mjs", import.meta.url));
const movesOutput = fileURLToPath(new URL("../node_modules/.cache/column-moves-tests.mjs", import.meta.url));
const mergeOutput = fileURLToPath(new URL("../node_modules/.cache/template-merge-tests.mjs", import.meta.url));
const savesOutput = fileURLToPath(new URL("../node_modules/.cache/template-saves-tests.mjs", import.meta.url));
const cardOutput = fileURLToPath(new URL("../node_modules/.cache/handwriting-card-tests.mjs", import.meta.url));
const listErrorsOutput = fileURLToPath(new URL("../node_modules/.cache/results-list-errors-tests.mjs", import.meta.url));
const windowOutput = fileURLToPath(new URL("../node_modules/.cache/correction-window-tests.mjs", import.meta.url));
const nameHintOutput = fileURLToPath(new URL("../node_modules/.cache/name-hint-tests.mjs", import.meta.url));
const momentaryOutput = fileURLToPath(new URL("../node_modules/.cache/momentary-refusals-tests.mjs", import.meta.url));
const graphicsOutput = fileURLToPath(new URL("../node_modules/.cache/graphics-card-tests.mjs", import.meta.url));
const plainOutput = fileURLToPath(new URL("../node_modules/.cache/process-plain-tests.mjs", import.meta.url));
const resendOutput = fileURLToPath(new URL("../node_modules/.cache/ai-resend-tests.mjs", import.meta.url));
const formLookOutput = fileURLToPath(new URL("../node_modules/.cache/form-look-tests.mjs", import.meta.url));
await mkdir(new URL("../node_modules/.cache/", import.meta.url), { recursive: true });
await build({ absWorkingDir: root, entryPoints: ["tests/LargeRuns.test.ts"], outfile: largeRunsOutput, bundle: true, platform: "node", format: "esm", packages: "external", jsx: "automatic" });
await build({ absWorkingDir: root, entryPoints: ["tests/LayerOrder.test.ts"], outfile: layerOutput, bundle: true, platform: "node", format: "esm", packages: "external" });
await build({ absWorkingDir: root, entryPoints: ["tests/VirtualRows.test.ts"], outfile: virtualOutput, bundle: true, platform: "node", format: "esm", packages: "external" });
await build({ absWorkingDir: root, entryPoints: ["tests/AiBatch.test.ts"], outfile: batchOutput, bundle: true, platform: "node", format: "esm", packages: "external", jsx: "automatic" });
await build({ absWorkingDir: root, entryPoints: ["tests/ResultColumns.test.ts"], outfile: columnsOutput, bundle: true, platform: "node", format: "esm", packages: "external" });
await build({ absWorkingDir: root, entryPoints: ["tests/RenamedColumns.test.ts"], outfile: renamedOutput, bundle: true, platform: "node", format: "esm", packages: "external" });
await build({ absWorkingDir: root, entryPoints: ["tests/CorrectionNote.test.ts"], outfile: correctionOutput, bundle: true, platform: "node", format: "esm", packages: "external" });
await build({ absWorkingDir: root, entryPoints: ["tests/FileColumns.test.ts"], outfile: fileColumnsOutput, bundle: true, platform: "node", format: "esm", packages: "external" });
await build({ absWorkingDir: root, entryPoints: ["tests/ColumnMoves.test.ts"], outfile: movesOutput, bundle: true, platform: "node", format: "esm", packages: "external" });
await build({ absWorkingDir: root, entryPoints: ["tests/TemplateMerge.test.ts"], outfile: mergeOutput, bundle: true, platform: "node", format: "esm", packages: "external" });
await build({ absWorkingDir: root, entryPoints: ["tests/TemplateSaves.test.ts"], outfile: savesOutput, bundle: true, platform: "node", format: "esm", packages: "external" });
await build({ absWorkingDir: root, entryPoints: ["tests/HandwritingCard.test.ts"], outfile: cardOutput, bundle: true, platform: "node", format: "esm", packages: "external", jsx: "automatic" });
await build({ absWorkingDir: root, entryPoints: ["tests/ResultsListErrors.test.ts"], outfile: listErrorsOutput, bundle: true, platform: "node", format: "esm", packages: "external" });
await build({ absWorkingDir: root, entryPoints: ["tests/CorrectionWindow.test.tsx"], outfile: windowOutput, bundle: true, platform: "node", format: "esm", packages: "external", jsx: "automatic" });
await build({ absWorkingDir: root, entryPoints: ["tests/NameHint.test.ts"], outfile: nameHintOutput, bundle: true, platform: "node", format: "esm", packages: "external", jsx: "automatic" });
await build({ absWorkingDir: root, entryPoints: ["tests/MomentaryRefusals.test.ts"], outfile: momentaryOutput, bundle: true, platform: "node", format: "esm", packages: "external" });
await build({ absWorkingDir: root, entryPoints: ["tests/GraphicsCard.test.tsx"], outfile: graphicsOutput, bundle: true, platform: "node", format: "esm", packages: "external", jsx: "automatic" });
await build({ absWorkingDir: root, entryPoints: ["tests/ProcessPlain.test.ts"], outfile: plainOutput, bundle: true, platform: "node", format: "esm", packages: "external", jsx: "automatic" });
await build({ absWorkingDir: root, entryPoints: ["tests/AiResend.test.tsx"], outfile: resendOutput, bundle: true, platform: "node", format: "esm", packages: "external", jsx: "automatic" });
await build({ absWorkingDir: root, entryPoints: ["tests/FormLook.test.tsx"], outfile: formLookOutput, bundle: true, platform: "node", format: "esm", packages: "external", jsx: "automatic" });
await build({
	absWorkingDir: root,
	entryPoints: ["tests/ReadingSettings.test.tsx"],
	outfile: output,
	bundle: true,
	platform: "node",
	format: "esm",
	packages: "external",
	jsx: "automatic",
	// The component checks inspect captions and behaviour; Edge checks the real assets.
	define: { "import.meta.glob": "__exampleAssets" },
	banner: { js: "const __exampleAssets = () => ({});" },
});
const result = spawnSync(process.execPath, ["--test", output, layerOutput, virtualOutput, batchOutput, columnsOutput, renamedOutput, correctionOutput, fileColumnsOutput, largeRunsOutput, movesOutput, mergeOutput, savesOutput, cardOutput, listErrorsOutput, windowOutput, nameHintOutput, momentaryOutput, graphicsOutput, plainOutput, resendOutput, formLookOutput], { stdio: "inherit" });
process.exit(result.status ?? 1);
