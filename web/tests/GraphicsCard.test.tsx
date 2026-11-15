import { test } from "node:test";
import assert from "node:assert/strict";
import { renderToStaticMarkup } from "react-dom/server";
import type { GraphicsCardState } from "../src/api/graphicsCard";
import { adapterLine, GraphicsCardView, statusTone } from "../src/components/GraphicsCard";

// Settings > Processing defaults > This computer's graphics card (ADR-059 item 36): the agent's words, the card list,
// what to do, and Check now (refused in words while CRATOR reads sheets, busy while a check runs).

const RTX = {
	name: "NVIDIA GeForce RTX 4060",
	maker: "NVIDIA",
	memory: "8 GB",
	memoryBytes: 8 * 2 ** 30,
	driverVersion: "32.0.15.6094",
	driverDate: "5 November 2024",
	nvidiaVersion: "560.94",
	used: true,
	note: "Automatic uses this one",
};
const BASIC = { ...RTX, name: "Microsoft Basic Render Driver", maker: "", memory: "0 MB", memoryBytes: 0, driverVersion: "", driverDate: "", nvidiaVersion: "", used: false, note: "Windows' own display without a graphics card driver: not used" };

function state(extra: Partial<GraphicsCardState>): GraphicsCardState {
	return {
		status: "found",
		summary: "NVIDIA GeForce RTX 4060: Automatic reads handwriting on it in runs of 300 sheets or more; not checked yet.",
		details: [],
		todo: "Press Check now to test it on this computer (it takes about a minute).",
		package: true,
		adapters: [RTX, BASIC],
		card: { name: RTX.name, maker: "NVIDIA", memory: "8 GB", weak: false },
		checked: null,
		job: null,
		reading: false,
		...extra,
	};
}

const render = (props: Partial<Parameters<typeof GraphicsCardView>[0]>) =>
	renderToStaticMarkup(<GraphicsCardView state={state({})} job={null} error="" choice="auto" onCheck={() => {}} {...props} />);

test("each adapter says its memory, its driver and why Automatic uses it or not", () => {
	assert.equal(adapterLine(RTX), "NVIDIA GeForce RTX 4060: 8 GB of its own memory, driver 32.0.15.6094 (NVIDIA 560.94) of 5 November 2024. Automatic uses this one.");
	assert.equal(adapterLine(BASIC), "Microsoft Basic Render Driver. Windows' own display without a graphics card driver: not used.");
	assert.equal(adapterLine({ ...RTX, nvidiaVersion: "", driverDate: "", note: "" }), "NVIDIA GeForce RTX 4060: 8 GB of its own memory, driver 32.0.15.6094.");
});

test("the status reads as its colour: ready green, a failed card red, a slower one amber", () => {
	assert.equal(statusTone("ready"), "success");
	assert.equal(statusTone("failed"), "error");
	assert.equal(statusTone("slower"), "warning");
	assert.equal(statusTone("none"), "warning");
	for (const status of ["same", "busy", "found", "weak", "not-installed"] as const) assert.equal(statusTone(status), "info");
});

test("the panel shows the summary, what to do, the list and Check now", () => {
	const html = render({});
	assert.match(html, /This computer(&#x27;|')s graphics card/);
	assert.match(html, /data-status="found"/);
	assert.match(html, /NVIDIA GeForce RTX 4060: Automatic reads handwriting on it/);
	assert.match(html, /Press Check now to test it/);
	assert.match(html, /What CRATOR found/);
	assert.match(html, /Automatic uses this one\./);
	assert.match(html, />Check now</);
	assert.doesNotMatch(html, /<details[^>]*open/); // the list folded while all is well
});

test("a card that could not be used says why and what to do, the list open, the driver's own words never", () => {
	const html = render({
		state: state({
			status: "failed",
			summary: "NVIDIA GeForce RTX 4060: CRATOR could not use it (the graphics card could not be used).",
			todo: "Update the graphics driver from the maker's site (nvidia.com), restart the computer if it asks you to, then press Check now again. Until then CRATOR reads handwriting on the processor.",
			details: ["Checked 15 November 2026 at 19:20.", "Handwriting is read on the processor until the check passes."],
			checked: { outcome: "refused", reason: "the graphics card could not be used", detail: "D3D12 device removed (0x887A0005)" },
		}),
	});
	assert.match(html, /notice error/);
	assert.match(html, /could not use it \(the graphics card could not be used\)/);
	assert.match(html, /Update the graphics driver from the maker(&#x27;|')s site \(nvidia\.com\)/);
	assert.match(html, /<details[^>]*open/);
	assert.match(html, /Checked 15 November 2026 at 19:20\./);
	assert.doesNotMatch(html, /D3D12/);
	assert.match(html, />Check now</);
});

test("while CRATOR reads sheets Check now is refused in words", () => {
	const html = render({ state: state({ reading: true }) });
	assert.match(html, /CRATOR is reading sheets on this computer: check the graphics card after that reading ends\./);
	assert.match(html, /<button[^>]*disabled[^>]*>Check now/);
});

test("while a check runs the button waits and the step is said", () => {
	const job = { id: "j1", kind: "graphics-check", label: "", state: "running" as const, progress: { done: 0, total: 0 }, message: "Reading test sheets on the graphics card", result: null, error: null, started: 0, finished: null };
	const html = render({ job });
	assert.match(html, /aria-busy="true"/);
	assert.match(html, /Checking…/);
	assert.match(html, /Reading test sheets on the graphics card/);
	assert.match(html, /about a minute/);
	assert.doesNotMatch(html, /Press Check now/); // what to do waits for the result
});

test("set Off above, the panel says the runs read on the processor and the card can still be checked", () => {
	assert.match(render({ choice: "off" }), /Set to Off above: runs read handwriting on the processor\. Check now still tests the card\./);
	assert.doesNotMatch(render({}), /Set to Off above/);
});

test("an error from the agent is shown under the panel, and nothing before the first answer", () => {
	assert.match(render({ error: "Request failed (500)" }), /Request failed \(500\)/);
	const loading = renderToStaticMarkup(<GraphicsCardView state={null} job={null} error="" choice="auto" onCheck={() => {}} />);
	assert.match(loading, /skeleton/);
});
