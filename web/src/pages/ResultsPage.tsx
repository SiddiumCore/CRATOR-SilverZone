import { memo, MutableRefObject, useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import {
	ArrowClockwise,
	ArrowDown,
	ArrowUp,
	CaretLeft,
	CaretRight,
	ChartBar,
	Check,
	CheckCircle,
	Columns,
	Database,
	DotsThree,
	FileCsv,
	FileXls,
	Files,
	FolderOpen,
	FolderSimplePlus,
	Info,
	CloudArrowUp,
	ListChecks,
	MagnifyingGlass,
	PencilSimple,
	Signature,
	Stop,
	Trash,
	WarningCircle,
	X,
	XCircle,
} from "@phosphor-icons/react";
import { errorMessage, isLicenceBlocked } from "../api/http";
import {
	aiBatchActive,
	bulkEditSheets,
	cancelJob,
	checkAiBatch,
	editSheet,
	exportRun,
	orderRunColumns,
	runTemplateColumns,
	setRunIntelligence,
	exportRunReadings,
	exportSelectedSheets,
	followJob,
	forgetRun,
	getAiBatch,
	getAiResend,
	listRuns,
	openRun,
	openRunPath,
	runHandwritingJob,
	runSheet,
	runSheetFiles,
	runSheets,
	runSummary,
	sheetImageUrl,
	startAiBatch,
	startRunHandwriting,
	undoBulkEdit,
	type AiBatch,
	type AiResendWhat,
	type BulkAction,
	type BulkResult,
	type HandwritingJobResult,
	type Issue,
	type Job,
	type Reading,
	type ResultColumn,
	type RunCounts,
	type RunEntry,
	type RunHandwriting,
	type RunSummary,
	type SheetDetail,
	type SheetEditResult,
	type SheetFilter,
	type SheetRow,
	type SheetSelection,
} from "../api/platform";
import { AiKeyDialog } from "../components/AiKey";
import { AiBatchStrip, aiBatchLine, doneText, RenameDialog, useSecondsNow } from "../components/AiBatch";
import { ScanMovesStatus } from "../components/ScanMoves";
import { batchProgress, checksText } from "../lib/aiBatch";
import { doneLines, errorsLine, failedWords, partlyAnswered, resendQuestion, stillUnsureLine } from "../lib/aiResend";
import { sayFolderWindowOpen } from "../lib/folderWindow";
import { ColumnOrderDialog } from "../components/ColumnOrder";
import { hiddenOf, titlesOf, toLayout } from "../lib/resultColumns";
import { fileColumns, leftOutOfFiles } from "../lib/fileColumns";
import { SaveReadingsDialog } from "../components/SaveReadings";
import { KeepEndName } from "../components/KeepEndName";
import { BulkBar, copyText, plural, SelectBox, SetValueDialog, type BulkBusy } from "../components/ResultsBulk";
import { SheetViewer, parseMarked, type ViewerFocus } from "../components/SheetViewer";
import { GuideLink } from "../guide/GuideLink";
import { columnOptions, lettersOnly, normalizeEntry, optionHint, toggleOption, type ColumnOptions } from "../lib/fieldOptions";
import { navigate, type Route } from "../lib/router";
import { SheetSaveQueue, withPatch, type SheetPatch } from "../lib/saveQueue";
import { formatDate, formatNumber, middleTruncate, useApp, usePolling } from "../lib/store";
import { filesBehindNotice, finishNotice, followFilesJob, handwritingLostNotice, shortProgress, writeResultFiles, type FilesResult } from "../lib/finishJob";
import { longestValues, revealTop, ROW_HEIGHT, rowWindow, VIRTUAL_FROM } from "../lib/virtualRows";
import { cancelList, isMomentary, ListChanged, listError, listIds, listMatch, listNames, listPage, listPosition, listProgress, ListPreparing, preparingText, ready, type ListProgress, type SheetsPage } from "../api/resultsList";
import { Button, EmptyState, IconButton, Menu, Notice, Panel, ProgressBar, Spinner, StatusBadge, Switch, useConfirm } from "../ui";

type FilterKey = "all" | "attention" | "review" | "error" | "multi" | "low_conf" | "light_mark" | "centre_mark" | "frame_check" | "icr_low" | "hw_crossed" | "hw_format" | "hw_disagree" | "pr_marked" | "cr_unclear" | "icr_date" | "icr_differs" | "unread" | "duplicate" | "incomplete" | "invalid" | "blank" | "edited";

/** `tip`/`tipDesc`: the chip's tooltip (issue filters take theirs from ISSUE_KINDS). */
const FILTERS: Array<{ key: FilterKey; label: string; status?: string; issue?: string; tip?: string; tipDesc?: string }> = [
	{ key: "all", label: "All", tip: "Every sheet in this batch" },
	{ key: "attention", label: "Needs attention", status: "review,error", tip: "Sheets to check", tipDesc: "Every sheet with at least one issue, plus the sheets that could not be read. Open a sheet to see why it is listed." },
	{ key: "error", label: "Errors", status: "error", tip: "Sheets that go to a person (Error = 1 in the result files)", tipDesc: "The corner markers were not found, the alignment is unsure, or the image could not be opened. A sheet printed on another form than the template is one too. Their answers are blank in the result files until you correct or verify them, or scan the sheet again." },
	{ key: "frame_check", label: "Alignment unsure", issue: "frame_check" },
	{ key: "multi", label: "Multiple marks", issue: "multi" },
	{ key: "low_conf", label: "Unclear marks", issue: "low_conf" },
	{ key: "light_mark", label: "Light marks", issue: "light_mark" },
	{ key: "centre_mark", label: "Read from centre", issue: "centre_mark" },
	{ key: "icr_low", label: "Unclear handwriting", issue: "icr_low" },
	{ key: "hw_crossed", label: "Possibly crossed out", issue: "hw_crossed" },
	{ key: "hw_format", label: "Not an e-mail or mobile", issue: "hw_format" },
	{ key: "hw_disagree", label: "Readers disagree", issue: "hw_disagree" },
	{ key: "pr_marked", label: "Printed details written on", issue: "pr_marked" },
	{ key: "cr_unclear", label: "Corrected value unclear", issue: "cr_unclear" },
	{ key: "icr_date", label: "Invalid dates", issue: "icr_date" },
	{ key: "icr_differs", label: "Differs from other sheets", issue: "icr_differs" },
	{ key: "incomplete", label: "Incomplete IDs", issue: "incomplete" },
	{ key: "invalid", label: "Wrong format", issue: "invalid" },
	{ key: "unread", label: "Codes not read", issue: "unread" },
	{ key: "duplicate", label: "Duplicate IDs", issue: "duplicate" },
	{ key: "blank", label: "Required blanks", issue: "blank" },
	{ key: "edited", label: "Edited", issue: "edited", tip: "Sheets a reviewer changed", tipDesc: "Sheets with a corrected value, or marked verified." },
];

/** The issue a filter lists: null for All, Needs attention, Errors and Edited. */
function filterIssue(key: FilterKey): string | null {
	const issue = FILTERS.find((item) => item.key === key)?.issue;
	return issue && issue !== "edited" ? issue : null;
}

// ------------------------------------------------------------- issue wording
//
// Plain wording for the agent's issue codes, shared by the Status column, the
// sheet panel's list and the filter tooltips. The agent's messages stay as they
// are (the exported files carry them); only their detail ("Multiple marks: AB")
// is shown here.

/** `text`: the issue; `one`/`many`: short forms for the Status column; `sheets`: what its filter lists. */
type IssueKind = { text: string; one: string; many: string; sheets?: string };

/** In order of importance: sheets not read first, then values that are likely wrong, then ones to confirm. */
const ISSUE_KINDS: Record<string, IssueKind> = {
	no_markers: { text: "Corner markers not found (sheet not read)", one: "Markers not found", many: "Markers not found" },
	unreadable: { text: "Image could not be opened", one: "Image not opened", many: "Image not opened" },
	// A whole-sheet doubt: every answer on the sheet may be misplaced.
	frame_check: { text: "Alignment unsure", one: "Alignment unsure", many: "Alignment unsure", sheets: "Sheets whose alignment is unsure, or that are printed on another form: check that the answers line up" },
	duplicate: { text: "Same ID as another sheet", one: "Duplicate ID", many: "duplicate IDs", sheets: "Sheets whose ID is also on another sheet" },
	multi: { text: "More than one bubble marked", one: "Multiple marks", many: "multiple marks", sheets: "Sheets with more than one bubble marked in a question" },
	unread: { text: "Barcode or QR code not read", one: "Code not read", many: "codes not read", sheets: "Sheets with a barcode or QR code that was not read" },
	incomplete: { text: "Blank position in an ID or number", one: "Incomplete ID", many: "incomplete IDs", sheets: "Sheets with a blank position in an ID or number" },
	icr_date: { text: "Not a valid date", one: "Invalid date", many: "invalid dates", sheets: "Sheets with a handwritten date that does not exist or has an empty box" },
	// The message names the form: "Not an e-mail address: abc@gma" (src/generic/value_checks.py).
	hw_format: {
		text: "Not an e-mail address or mobile number",
		one: "Not an e-mail or mobile",
		many: "e-mail addresses or mobile numbers not in their form",
		sheets: "Sheets with an e-mail address or mobile number that is not in its form (part of it written outside its box, a digit missing): checked by AI with With AI check",
	},
	// A mobile number the offline reader was sure of that AI read as another number (AI's reading stays; the
	// message names the offline reading: "offline read 9876543210"; owner, 9 November 2026).
	hw_disagree: {
		text: "AI and the offline reader read different numbers",
		one: "Readers disagree",
		many: "mobile numbers the two readers read differently",
		sheets: "Sheets with a mobile number AI read differently from the offline reader (AI's reading is in the cell, the offline one in the note): check it on the scan",
	},
	icr_differs: {
		text: "Differs from what most sheets read",
		one: "Differs from other sheets",
		many: "values that differ from other sheets",
		sheets: "Sheets whose value differs from the one most sheets have, in a box set to Same on every sheet (misread, or the student wrote something else)",
	},
	invalid: { text: "Doesn't match the expected format", one: "Wrong format", many: "wrong formats", sheets: "Sheets with a value that doesn't match its expected format" },
	blank: { text: "Required answer left blank", one: "Required blank", many: "required blanks", sheets: "Sheets with a required answer left blank" },
	icr_low: { text: "Unclear handwriting", one: "Unclear handwriting", many: "unclear handwriting boxes", sheets: "Sheets with handwriting the reader was unsure of" },
	// A corrected value of the printed details AI could not read for sure (ADR-068): blank, named in Handwriting To Check.
	cr_unclear: {
		text: "Corrected by hand, not clear enough to read",
		one: "Corrected value unclear",
		many: "corrected values AI could not read",
		sheets: "Sheets whose printed details were corrected but AI could not read a corrected value for sure: its column is blank and named in Handwriting To Check; read it on the scan",
	},
	hw_crossed: { text: "Possibly crossed out or overwritten", one: "Possibly crossed out or overwritten", many: "possibly crossed-out or overwritten handwriting boxes", sheets: "Sheets with handwriting that may be crossed out or overwritten" },
	low_conf: { text: "Unclear mark (light or partly filled)", one: "Unclear mark", many: "unclear marks", sheets: "Sheets with a bubble marked lightly or only partly filled" },
	light_mark: { text: "Light mark, read because of the template's Light marks setting", one: "Light mark", many: "light marks", sheets: "Sheets with a faint mark that is read only because the template's Light marks setting is above Standard" },
	centre_mark: {
		text: "Read from the bubble's centre (a filled bubble in a one- or two-bubble question)",
		one: "Read from centre",
		many: "marks read from the centre",
		sheets: "Sheets with a one- or two-bubble question (such as Absent) read only because its bubble's centre is filled: check it",
	},
	// Printed details (SilverZone, owner 11 November 2026; src/generic/printed_check.py): a sheet a student wrote on in
	// the printed details; 1 in the Correction column of the result files. A note, not a problem: last, after the
	// sheet's problems (first only when its filter is chosen). No ": " in the text (it would read as a detail).
	pr_marked: {
		text: "Printed details written on, check for a correction",
		one: "Printed details written on",
		many: "Printed details written on",
		sheets: "Sheets a student wrote on in the printed details (a name, a class): 1 in the Correction column of the result files, for the team to check",
	},
};
const ISSUE_ORDER = Object.keys(ISSUE_KINDS);

/** A light mark's reason as the agent writes it: "read because Light marks is set to Sensitive" (joined grids put "position 3, " first). */
const LIGHT_MARK_REASON = /(?:^|,\s*)read because Light marks is set to (.+)$/;
const SEVERAL_FILTERS = "A sheet can have several issues, so it can be listed under more than one filter. Open a sheet to see all of its issues.";
const FILE_COLUMNS_HELP = "CRATOR's own columns as the result files write them for this sheet, under their titles. They change as you type a value or mark the sheet verified. Correction is blank on a sheet whose printed details were not checked (Handwriting Off, or the sheet could not be aligned).";
/** Issue lines a status tooltip lists before "…and N more". */
const TIP_LINES = 12;

function issueKind(item: Issue): IssueKind {
	const known = ISSUE_KINDS[item.code];
	if (known && item.code === "hw_format") {
		// Name the form the reading is not in: "Not an e-mail address" / "Not a mobile number".
		const form = item.msg.split(": ")[0];
		return form ? { ...known, text: form, one: form } : known;
	}
	if (known && item.code === "light_mark") {
		// Name the level: "Light mark, read because Light marks is set to Sensitive".
		const level = LIGHT_MARK_REASON.exec(item.msg.slice(item.msg.indexOf(": ") + 2))?.[1];
		return level ? { ...known, text: `Light mark, read because Light marks is set to ${level}` } : known;
	}
	if (known) return known;
	const text = item.msg.split(": ")[0] || item.code;
	return { text, one: text, many: text };
}

/** What the agent's message adds to the wording: the marked bubbles, the other sheets with the ID… */
function issueDetail(item: Issue): string {
	const at = item.msg.indexOf(": ");
	if (at < 0) return "";
	const detail = item.msg.slice(at + 2).trim();
	if (item.code === "incomplete" && detail === "blank position inside the value") return ""; // the wording says it; handwriting boxes name the box ("box 4 empty")
	if (item.code === "invalid") return detail.replace(/\s*does not match the expected format$/, "");
	if (item.code === "light_mark") return detail.replace(LIGHT_MARK_REASON, ""); // the wording names the level; a position stays
	return detail;
}

function issueLine(item: Issue): string {
	const detail = issueDetail(item);
	return `${issueKind(item).text}${detail ? ` (${detail})` : ""}`;
}

type IssueGroup = { code: string; kind: IssueKind; items: Issue[] };

/** A sheet's issues by kind, most important first (`lead`, the filtered kind, before all others). */
function groupIssues(issues: Issue[], lead: string | null): IssueGroup[] {
	const groups = new Map<string, Issue[]>();
	for (const item of issues) {
		const list = groups.get(item.code);
		if (list) list.push(item);
		else groups.set(item.code, [item]);
	}
	const rank = (code: string) => (code === lead ? -1 : ISSUE_ORDER.includes(code) ? ISSUE_ORDER.indexOf(code) : ISSUE_ORDER.length);
	return Array.from(groups, ([code, items]) => ({ code, kind: issueKind(items[0]), items })).sort((a, b) => rank(a.code) - rank(b.code));
}

/** "Unclear handwriting · 3 codes not read" */
function issueSummary(groups: IssueGroup[]): string {
	return groups.map((group) => (group.items.length === 1 ? group.kind.one : `${formatNumber(group.items.length)} ${group.kind.many}`)).join(" · ");
}

/** One line per issue, "column — reason", for a tooltip. */
function issueList(groups: IssueGroup[]): string {
	const lines = groups.flatMap((group) => group.items.map((item) => (item.col ? `${item.col} — ${issueLine(item)}` : issueLine(item))));
	return lines.length > TIP_LINES ? [...lines.slice(0, TIP_LINES), `…and ${formatNumber(lines.length - TIP_LINES)} more`].join("\n") : lines.join("\n");
}

/**
 * Status of a flagged sheet: the badge, why it is flagged, and every issue in
 * the tooltip. Memoised: ticking a row does not work out its reasons again.
 */
const StatusReasons = memo(function StatusReasons({ status, issues, lead }: { status: SheetRow["status"]; issues: Issue[]; lead: string | null }) {
	const groups = groupIssues(issues, lead);
	const error = status === "error";
	// An alignment-unsure sheet is an error too (in-house rule): it was read, but its answers stay out of the result files.
	const unsure = error && issues.some((item) => item.code === "frame_check");
	const Icon = error ? XCircle : WarningCircle;
	const title = unsure ? "Error: the alignment is unsure" : error ? "Error: the sheet was not read" : `Needs review: ${plural(issues.length, "issue")}`;
	const desc = issueList(groups) + (unsure
		? "\nIts answers are shown here but left blank in the result files. If they match the scan, mark the sheet verified. If not, scan it again, or process it with its own form's template."
		: error ? "\nType its values by hand and mark it verified, or scan it again." : "");
	return (
		<span className="status-cell" data-tip={title} data-tip-desc={desc} data-tip-side="right">
			<span className={`badge ${status} badge-icon`} role="img" aria-label={error ? "Error" : "Needs review"}>
				<Icon size={13} weight="fill" />
			</span>
			<span className={`status-reason ${error ? "error" : ""}`}>{issueSummary(groups)}</span>
		</span>
	);
});

/** Back to the Evaluate screen that opened these results (only an Evaluate link: never an address elsewhere). */
function evaluateBack(value: string | null): string | null {
	if (!value) return null;
	let hash = value;
	if (!hash.startsWith("#")) {
		try {
			hash = decodeURIComponent(hash);
		} catch {
			return null;
		}
	}
	return /^#\/evaluate(?:[?/]|$)/.test(hash) ? hash : null;
}

/** "the handwriting box" / "the 3 handwriting boxes" of the run's template. */
function handwritingBoxes(hw: RunHandwriting): string {
	return hw.zones === 1 ? "the handwriting box" : `the ${formatNumber(hw.zones)} handwriting boxes`;
}

/** The readers a reading started here uses: the offline reader, AI, or both (a batch from before the Offline / AI choice). */
function handwritingEngines(hw: RunHandwriting): string {
	return [hw.engines.includes("local") ? "the offline reader" : "", hw.engines.includes("gemini") ? "AI" : ""].filter(Boolean).join(" and ") || "the handwriting reader";
}

/** “Contact details” / “Contact details”, “Address” */
function quoteNames(names: string[]): string {
	return names.map((name) => `“${name}”`).join(", ");
}

/** "the handwriting box" / "both handwriting boxes" / "all 3 handwriting boxes" (the reading dialogs). */
function boxesPhrase(count: number): string {
	return count === 1 ? "the handwriting box" : count === 2 ? "both handwriting boxes" : `all ${formatNumber(count)} handwriting boxes`;
}

/** AI requests a reading of every sheet makes: one per sheet that could be read (an unaligned sheet makes none). */
function aiRequests(counts: { total: number; error: number }): number {
	return Math.max(0, counts.total - counts.error);
}

/** Tooltip of "Continue reading handwriting": an earlier reading stopped part-way. */
function continueTip(hw: RunHandwriting): string {
	const left = hw.missing + hw.failed;
	if (!left) return "The last reading stopped before its values were added to the results. This adds them; nothing is read again.";
	const failed = hw.failed ? ` (${formatNumber(hw.failed)} of them failed before)` : "";
	const cost = hw.engines.includes("gemini") ? " AI costs one request per sheet." : "";
	return `The last reading stopped part-way. This reads the handwriting on the ${plural(left, "sheet")} not read yet${failed}; sheets already read are kept.${cost}`;
}

/** The handwriting command the screen offers: read, continue a reading that stopped, retry failed sheets, or none. */
function handwritingOffer(hw: RunHandwriting): "read" | "continue" | "retry" | null {
	if (hw.zones === 0) return null; // the batch's reader can read no box (only AI can: see the AI line)
	if (!hw.read && hw.done === 0) return "read";
	if (!hw.read || hw.missing > 0 || hw.unsaved > 0) return "continue";
	return hw.failed > 0 ? "retry" : null;
}

/** "CSV", "CSV and Excel", "CSV, Excel and Access". */
function listWords(words: string[]): string {
	return words.length > 2 ? `${words.slice(0, -1).join(", ")} and ${words[words.length - 1]}` : words.join(" and ");
}

/** The result files a rebuild wrote ("files" of the export or handwriting answer). */
function writtenNames(files: Record<string, unknown>): string[] {
	return [files.csv ? "CSV" : "", files.xlsx ? "Excel" : "", files.accdb ? "Access" : ""].filter(Boolean);
}

/** The agent's reason as a sentence (it may end without a full stop, e.g. a file path). */
function sentence(text: string): string {
	const trimmed = text.trim();
	return /[.!?]$/.test(trimmed) ? trimmed : `${trimmed}.`;
}

/**
 * The list loads every sheet (owner, 8 November 2026: it stopped at 400): the first rows at once, the rest in
 * blocks behind them, and only the rows in view are drawn (lib/virtualRows.ts), so a batch of thousands
 * scrolls like a short one. The agent gives at most 2,000 rows a request.
 */
const FIRST_ROWS = 400;
const MORE_ROWS = 2000;
/** The list comes from the agent's index in pages of this many rows, as they come into view (ADR-056 stage 2). */
const PAGE_ROWS = 200;
/** Rows fetched beyond each edge of the view (and ahead of J/K), so walking the list never waits on a page in view. */
const PREFETCH_ROWS = 400;
void FIRST_ROWS;
void MORE_ROWS;
/** A typed value saves itself this long after the last key press. */
const AUTOSAVE_MS = 500;
/** "Saving…" only shows when a save takes longer than this (no flicker on fast saves). */
const SAVING_DELAY_MS = 150;
/** Stop reading takes the place of the button that started the reading: it works only after this long, so a double click does not stop the reading it just started. */
const STOP_ARM_MS = 1000;

/** Keys typed here are text, not review shortcuts (row checkboxes are not text fields). */
const TYPING_TARGET = "input:not([type='checkbox']):not([type='radio']), textarea, select, [contenteditable], [role='dialog']";

export function ResultsPage({ route }: { route: Route }) {
	const dir = route.query.get("dir");
	if (!dir) return <RunPickerView />;
	const back = evaluateBack(route.query.get("back"));
	return (
		<ReviewView
			key={`${dir}|${route.query.get("q") ?? ""}|${route.query.get("col") ?? ""}`}
			dir={dir}
			initialFilter={FILTERS.some((item) => item.key === route.query.get("filter")) ? (route.query.get("filter") as FilterKey) : "all"}
			initialQuery={route.query.get("q") ?? ""}
			initialColumn={route.query.get("col")}
			back={back ? { href: back, label: route.query.get("backLabel")?.trim() || "Evaluate" } : null}
		/>
	);
}

// ----------------------------------------------------------------- run list

function RunPickerView() {
	const { toast, syncReviewCount } = useApp();
	const confirm = useConfirm();
	const [runs, setRuns] = useState<RunEntry[] | null>(null);
	const [opening, setOpening] = useState(false);
	const [renaming, setRenaming] = useState<RunEntry | null>(null);
	const [checking, setChecking] = useState(false);
	// Each batch's last known state: a batch whose AI answers arrive while the list is open says so.
	const seen = useRef<Map<string, AiBatch["state"]>>(new Map());
	const listTries = useRef(0);
	const load = useCallback(() => {
		listRuns()
			.then((response) => {
				listTries.current = 0;
				setRuns(response.runs);
				// The sidebar badge follows the same list (deleted or removed results drop out).
				syncReviewCount(response.runs);
				for (const run of response.runs) {
					const before = seen.current.get(run.dir);
					const now = run.aiBatch?.state;
					if (before && now && before !== now && aiBatchActive({ state: before } as AiBatch) && !aiBatchActive(run.aiBatch)) {
						const name = run.label || run.name;
						if (now === "done") toast("success", `AI's answers are in: ${name}`, doneText(run.aiBatch!));
						else toast("info", `${name}: ${run.aiBatch!.message}`);
					}
					if (now) seen.current.set(run.dir, now);
				}
			})
			.catch((error) => {
				// The list of batches being written at that instant (503): asked again, never shown empty for it.
				if (isMomentary(error) && listTries.current < 10) {
					listTries.current += 1;
					window.setTimeout(() => load(), 1000);
					return;
				}
				listTries.current = 0;
				setRuns((current) => current ?? []);
				toast("error", "Results could not be listed", errorMessage(error));
			});
	}, [toast, syncReviewCount]); // eslint-disable-line react-hooks/exhaustive-deps
	useEffect(load, [load]);
	// While a batch waits for Google the list follows it (the agent asks Google every 30 seconds while it reads).
	const waiting = (runs ?? []).filter((run) => aiBatchActive(run.aiBatch));
	usePolling(load, 10000, waiting.length > 0);
	const now = useSecondsNow(waiting.length > 0, 15000);
	const checkAll = async () => {
		setChecking(true);
		try {
			await checkAiBatch();
			window.setTimeout(load, 2500);
		} catch (error) {
			toast("error", "Could not check now", errorMessage(error));
		} finally {
			window.setTimeout(() => setChecking(false), 2500);
		}
	};

	const open = async () => {
		setOpening(true);
		try {
			const response = await openRun({ pick: true });
			navigate("results", { dir: response.dir });
		} catch (error) {
			if (sayFolderWindowOpen(error, toast)) return;
			const message = errorMessage(error);
			if (!message.includes("No folder")) toast("error", "Could not open results", message);
		} finally {
			setOpening(false);
		}
	};

	return (
		<div className="page">
			<div className="page-inner">
				<div className="page-head">
					<div>
						<div className="page-title">
							<h1>Results</h1>
							<GuideLink id="results" title="Review results" size="md" />
						</div>
						<p className="lede">Review flagged sheets, correct values with the scan side by side, and export clean CSV and Excel files.</p>
					</div>
					<div className="row gap-2">
							{waiting.length > 0 && (
								<Button
									icon={<CloudArrowUp size={15} />}
									onClick={() => void checkAll()}
									loading={checking}
									data-tip="Check now"
									data-tip-desc={`Asks Google now about the ${waiting.length === 1 ? "batch" : `${waiting.length} batches`} waiting for AI's answers, instead of at the next check (every 30 seconds while Google reads (every 2 minutes after half an hour)).`}
								>
									Check now
								</Button>
							)}
						<Button icon={<FolderSimplePlus size={15} />} onClick={open} loading={opening}>
							Open results folder
						</Button>
					</div>
				</div>
				<Panel bodyClass="">
					{runs === null ? (
						<div className="panel-body col gap-3">
							<div className="skeleton" style={{ height: 44 }} />
							<div className="skeleton" style={{ height: 44 }} />
						</div>
					) : runs.length ? (
						<table className="table runs-table">
							<colgroup>
								<col />
								<col style={{ width: "15%" }} />
								<col style={{ width: 76 }} />
								<col style={{ width: 84 }} />
								<col style={{ width: 214 }} />
								<col style={{ width: 168 }} />
								<col style={{ width: 52 }} />
							</colgroup>
							<thead>
								<tr>
									<th>Results</th>
									<th>Template</th>
									<th className="num">Sheets</th>
									<th className="num">Flagged</th>
									<th>AI</th>
									<th>Processed</th>
									<th />
								</tr>
							</thead>
							<tbody>
								{runs.map((run) => {
									const flagged = (run.counts?.review ?? 0) + (run.counts?.error ?? 0);
									const line = run.aiBatch ? aiBatchLine(run.aiBatch, now) : null;
									return (
										<tr
										key={run.dir}
										className="clickable-row"
										tabIndex={0}
										aria-label={`Open results ${run.label || run.name}`}
										onClick={() => navigate("results", { dir: run.dir })}
										onKeyDown={(event) => {
											if ((event.key === "Enter" || event.key === " ") && event.target === event.currentTarget) {
												event.preventDefault();
												navigate("results", { dir: run.dir });
											}
										}}
									>
											<td>
												<div className="col" style={{ gap: 0, minWidth: 0 }}>
													<strong className="truncate-host">
														<KeepEndName name={run.label || run.name} />
													</strong>
													<span className="xsmall muted truncate" title={run.dir}>
														{run.label ? `${run.name} · ` : ""}
														{middleTruncate(run.dir, run.label ? 56 : 72)}
													</span>
												</div>
											</td>
											<td className="truncate" title={run.template}>{run.template}</td>
											<td className="num">{formatNumber(run.counts?.total)}</td>
											<td className="num">{flagged ? <span className="badge review">{formatNumber(flagged)}</span> : <span className="badge ok">0</span>}</td>
											<td className="truncate">
												{line ? (
													<div className="col" style={{ gap: 3, minWidth: 0 }}>
														<span className={`badge ${line.tone === "neutral" ? "" : line.tone} truncate`} data-tip={line.text} data-tip-desc={line.detail}>
															{line.text}
														</span>
														{run.aiBatch && aiBatchActive(run.aiBatch) && batchProgress(run.aiBatch) && (
															<ProgressBar value={batchProgress(run.aiBatch)!.value} max={batchProgress(run.aiBatch)!.max} thin label={`${run.label || run.name}: AI batch progress`} />
														)}
													</div>
												) : (
													<span className="muted">-</span>
												)}
											</td>
											<td className="small muted">{formatDate(run.created)}</td>
											<td onClick={(event) => event.stopPropagation()}>
												<Menu
													trigger={(props) => (
														<IconButton label={`More actions for ${run.label || run.name}`} size="sm" {...props}>
															<span aria-hidden>⋯</span>
														</IconButton>
													)}
												>
													{(close) => (
														<>
															<button type="button" onClick={() => (close(), setRenaming(run))}>
																<PencilSimple size={15} /> Rename…
															</button>
															<button type="button" onClick={() => (close(), navigate("evaluate", { dir: run.dir }))}>
																<ChartBar size={15} /> Grade
															</button>
															<button type="button" onClick={() => (close(), void openRunPath(run.dir, "folder").catch((error) => toast("error", "Could not open the folder", errorMessage(error))))}>
																<FolderOpen size={15} /> Open folder
															</button>
															<hr />
															<button
																type="button"
																className="danger"
																onClick={async () => {
																	close();
																	const ok = await confirm({ title: "Remove from the list?", body: "Files on disk are kept. You can open the folder again later.", confirmLabel: "Remove" });
																	if (ok) {
																		try {
																			await forgetRun(run.dir);
																			load();
																		} catch (error) {
																			toast("error", "Could not remove it from the list", errorMessage(error));
																		}
																	}
																}}
															>
																<Trash size={15} /> Remove from list
															</button>
														</>
													)}
												</Menu>
											</td>
										</tr>
									);
								})}
							</tbody>
						</table>
					) : (
						<EmptyState icon={<ListChecks size={22} />} title="No results yet" actions={<Button variant="primary" onClick={() => navigate("process")}>Process sheets</Button>}>
							Finished runs show up here. You can also open the output folder of an earlier CRATOR run.
						</EmptyState>
					)}
				</Panel>
				<RenameDialog
					dir={renaming?.dir ?? null}
					current={renaming?.label ?? ""}
					folder={renaming?.name ?? ""}
					onClose={() => setRenaming(null)}
					onSaved={() => load()}
				/>
			</div>
		</div>
	);
}

// --------------------------------------------------------------- review view

/** Sheets ticked for a bulk action: listed ones, or every sheet matching the filter and search. */
type Selection = { all: boolean; ids: ReadonlySet<number> };
const NO_SELECTION: Selection = { all: false, ids: new Set<number>() };

type SaveState = "idle" | "saving" | "saved" | "error";

type RowActions = {
	open: (i: number) => void;
	openCell: (i: number, column: string) => void;
	check: (i: number, range: boolean) => void;
};

function withCounts(summary: RunSummary, counts: RunCounts): RunSummary {
	return { ...summary, statusCounts: counts.statusCounts, issueCounts: counts.issueCounts, reviewedCount: counts.reviewedCount };
}

/** The table fields of a sheet (a detail answer also carries marks, stats, zones…). */
function rowOf(sheet: SheetRow): SheetRow {
	const { i, file, rel, folder, status, issues, edited, verified, values, printedUnchecked } = sheet;
	return { i, file, rel, folder, status, issues, edited, verified, values, printedUnchecked: Boolean(printedUnchecked) };
}

function replaceRow(rows: Array<SheetRow | undefined>, row: SheetRow): Array<SheetRow | undefined> {
	const at = rows.findIndex((item) => item?.i === row.i);
	if (at < 0) return rows;
	const next = rows.slice();
	next[at] = row;
	return next;
}

/** Drop ticked sheets the list no longer shows, so no hidden sheet stays selected. */
function pruneSelection(current: Selection, rows: SheetRow[], total: number): Selection {
	if (current.all) return total > 0 ? current : NO_SELECTION;
	if (!current.ids.size) return current;
	const visible = new Set(rows.map((row) => row.i));
	let dropped = false;
	const ids = new Set<number>();
	current.ids.forEach((i) => (visible.has(i) ? ids.add(i) : (dropped = true)));
	return dropped ? { all: false, ids } : current;
}

function ReviewView({
	dir,
	initialFilter,
	initialQuery = "",
	initialColumn = null,
	back = null,
}: {
	dir: string;
	initialFilter: FilterKey;
	initialQuery?: string;
	initialColumn?: string | null;
	/** Opened from a student in Evaluate: the way back there. */
	back?: { href: string; label: string } | null;
}) {
	const { toast, refreshReviewCount, prefs, ai, licence } = useApp();
	const confirm = useConfirm();
	const [summary, setSummary] = useState<RunSummary | null>(null);
	// Bumped whenever the summary changes, so a slow seal-poll answer cannot replace counts that an
	// edit made after the poll started (inspection W6).
	const summaryVersion = useRef(0);
	useEffect(() => {
		summaryVersion.current += 1;
	}, [summary]);
	useEffect(() => {
		if (!summary?.sealPending || !licence?.enforced || licence.type !== "demo") return;
		const timer = window.setInterval(() => {
			const asked = summaryVersion.current;
			void runSummary(dir)
				.then((next) => {
					if (summaryVersion.current === asked) setSummary(next);
				})
				.catch(() => void 0);
		}, 5000);
		return () => window.clearInterval(timer);
	}, [dir, summary?.sealPending, licence?.enforced, licence?.type]);
	const [loadError, setLoadError] = useState<string | null>(null);
	const [filter, setFilter] = useState<FilterKey>(initialFilter);
	const [query, setQuery] = useState(initialQuery);
	// One slot per sheet of the list (`total`), filled page by page as rows come into view (ADR-056 stage 2).
	const [rows, setRows] = useState<Array<SheetRow | undefined>>([]);
	const [total, setTotal] = useState(0);
	// The batch's list is being prepared (first open on this computer, the Intelligence switch, a new template, a big
	// handwriting reading folded in): how far it got.
	const [preparing, setPreparing] = useState<ListProgress | null>(null);
	/** Bumped to ask for the open sheet again after the agent could not give it for a moment (while the list is being
	 * updated, as long as that goes on, up to 10 minutes; otherwise about a minute: then the error is said). */
	const [detailRetry, setDetailRetry] = useState(0);
	const detailTries = useRef<{ i: number | null; n: number }>({ i: null, n: 0 });
	const preparingRef = useRef(preparing);
	preparingRef.current = preparing;
	const [loadingRows, setLoadingRows] = useState(false);
	const [selectedIndex, setSelectedIndex] = useState<number | null>(null);
	const [detail, setDetail] = useState<SheetDetail | null>(null);
	const [selectedColumn, setSelectedColumn] = useState<string | null>(null);
	const [focus, setFocus] = useState<ViewerFocus>(null);
	const [imageVersion, setImageVersion] = useState(0);
	const [exporting, setExporting] = useState(false);
	const [exportProgress, setExportProgress] = useState("");
	const [hwJob, setHwJob] = useState<Job | null>(null);
	const [hwStopping, setHwStopping] = useState(false);
	const [hwStopArmed, setHwStopArmed] = useState(true);
	const [selection, setSelection] = useState<Selection>(NO_SELECTION);
	const [selectionNote, setSelectionNote] = useState<string | null>(null);
	const [bulkBusy, setBulkBusy] = useState<BulkBusy>(null);
	const [setValueOpen, setSetValueOpen] = useState(false);
	const [aiKeyOpen, setAiKeyOpen] = useState(false);
	const [orderOpen, setOrderOpen] = useState(false);
	const [ordering, setOrdering] = useState(false);
	const [switchingIntelligence, setSwitchingIntelligence] = useState(false);
	const [readingsOpen, setReadingsOpen] = useState(false);
	const [savingReadings, setSavingReadings] = useState(false);
	// The batch's Google batch (AI at half price; agent/ai_batches.py), and its name.
	const [aiBatch, setAiBatch] = useState<AiBatch | null>(null);
	const [renamingOpen, setRenamingOpen] = useState(false);
	const [sendingBatch, setSendingBatch] = useState(false);
	useEffect(() => setAiBatch(summary?.aiBatch ?? null), [summary?.aiBatch]);
	// Its Google batch's state not read just now: the batch opens all the same and the strip is asked for again.
	const aiBatchUnread = Boolean(summary?.aiBatchUnread) && !aiBatch;
	useEffect(() => {
		if (!aiBatchUnread || !summary?.dir) return;
		let stop = false;
		const ask = (tries: number) =>
			getAiBatch(summary.dir)
				.then((answer) => {
					if (!stop) setAiBatch(answer.batch);
				})
				.catch(() => {
					if (!stop && tries < 10) window.setTimeout(() => ask(tries + 1), 2000);
				});
		const timer = window.setTimeout(() => ask(0), 1000);
		return () => {
			stop = true;
			window.clearTimeout(timer);
		};
	}, [aiBatchUnread, summary?.dir]);
	/** Read the open sheet again (after the Intelligence switch). */
	const [sheetVersion, setSheetVersion] = useState(0);
	// What to do once a key is saved in the key dialog (read the unsure boxes, or the boxes set to AI).
	const afterAiKey = useRef<(() => void) | null>(null);
	const [saveState, setSaveState] = useState<SaveState>("idle");
	const tableRef = useRef<HTMLDivElement>(null);
	const sheetPaneRef = useRef<HTMLElement>(null);
	// A cell click selects a sheet AND a column; keep that column when the sheet loads.
	const pendingColumn = useRef<string | null>(initialColumn);
	const positionRef = useRef(0);
	const selectedRef = useRef<number | null>(selectedIndex);
	selectedRef.current = selectedIndex;
	const rowsRef = useRef(rows);
	rowsRef.current = rows;
	const totalRef = useRef(total);
	totalRef.current = total;
	const selectionRef = useRef(selection);
	selectionRef.current = selection;
	const anchorRef = useRef<number | null>(null);
	const rowsSeq = useRef(0);
	// The filter and search of the list the table shows (loadRows): the same list read again is swapped whole.
	const listedKey = useRef<string | null>(null);
	const editorDirty = useRef(false);
	const timers = useRef<{ saving?: number; saved?: number; note?: number; arm?: number }>({});
	const saveFailed = useRef(false);
	const summaryReady = summary !== null;
	/** The issue the active filter lists: an opened sheet shows that issue first. */
	const lead = filterIssue(filter);
	const leadRef = useRef(lead);
	leadRef.current = lead;

	// ---------------------------------------------------------- saving edits
	//
	// Edits show at once (optimistic) and are saved one request at a time by
	// the queue. Each answer is remembered with an increasing number, so a list
	// or sheet request that started before a save landed cannot bring back the
	// older value; values not confirmed yet are laid over every fresh answer.

	const savedEpoch = useRef(0);
	const savedLog = useRef(new Map<number, { epoch: number; row: SheetRow }>());
	const queueHandlers = useRef<{ onSaved: (i: number, result: SheetEditResult) => void; onFailed: (i: number, error: unknown) => void; onBusyChange: (busy: boolean) => void }>(null!);
	const queueRef = useRef<SheetSaveQueue<SheetEditResult> | null>(null);
	const dirRef = useRef(dir);
	dirRef.current = dir;
	if (!queueRef.current) {
		queueRef.current = new SheetSaveQueue<SheetEditResult>({
			send: async (i, patch) => {
				try {
					return ready(await editSheet(dirRef.current, i, patch.values, patch.verified));
				} catch (error) {
					throw listError(error);
				}
			},
			onSaved: (i, result) => queueHandlers.current.onSaved(i, result),
			onFailed: (i, _patch, error) => queueHandlers.current.onFailed(i, error),
			onBusyChange: (busy) => queueHandlers.current.onBusyChange(busy),
		});
	}
	const queue = queueRef.current;

	/** A sheet as the agent sent it, with saves that landed since `since` and unsaved edits on top. */
	const freshen = useCallback(
		<T extends SheetRow>(sheet: T, since: number): T => {
			const logged = savedLog.current.get(sheet.i);
			const base = logged && logged.epoch > since ? { ...sheet, ...logged.row } : sheet;
			const pending = queue.pending(sheet.i);
			return pending ? withPatch(base, pending) : base;
		},
		[queue],
	);

	const quietTimer = useRef<number | undefined>(undefined);
	/** After a save: the list as it is now, rows and counts together, without moving the open sheet. */
	const quietRefresh = () => {
		window.clearTimeout(quietTimer.current);
		quietTimer.current = window.setTimeout(() => void queueRef.current?.idle().then(() => loadRowsRef.current?.(false)), 120);
	};

	const showSheet = useCallback((sheet: SheetRow) => {
		const row = rowOf(sheet);
		setRows((current) => replaceRow(current, row));
		setDetail((current) => (current && current.i === row.i ? { ...current, ...row } : current));
	}, []);

	queueHandlers.current = {
		onSaved: (i, result) => {
			if (!result.sheet) {
				// Saved, but answered without its row (the list is being updated with it): the sheet and the list are read again.
				if (selectedRef.current === i) setSheetVersion((value) => value + 1);
				quietRefresh();
				return;
			}
			savedLog.current.set(i, { epoch: ++savedEpoch.current, row: rowOf(result.sheet) });
			const pending = queue.pending(i);
			showSheet(pending ? withPatch(result.sheet, pending) : result.sheet);
			// The rows in view and the counts are read again together, from the list as it is after this save.
			quietRefresh();
		},
		onFailed: (i, error) => {
			saveFailed.current = true;
			listPreparing(error); // the list is being prepared: the screen shows how far it got
			toast("error", "Change not saved", errorMessage(error));
			// Show the agent's values again, keeping edits that are still waiting.
			runSheet(dir, i)
				.then((sheet) => {
					const pending = queue.pending(i);
					showSheet(pending ? withPatch(sheet, pending) : sheet);
				})
				.catch(() => void 0);
		},
		onBusyChange: (busy) => {
			window.clearTimeout(timers.current.saving);
			window.clearTimeout(timers.current.saved);
			if (busy) {
				saveFailed.current = false;
				timers.current.saving = window.setTimeout(() => setSaveState("saving"), SAVING_DELAY_MS);
				return;
			}
			if (saveFailed.current) setSaveState("error");
			else {
				setSaveState("saved");
				timers.current.saved = window.setTimeout(() => setSaveState("idle"), 1800);
			}
			refreshReviewCount();
		},
	};

	const saveSheet = useCallback(
		(i: number, patch: SheetPatch) => {
			setRows((current) => {
				const at = current.findIndex((row) => row?.i === i);
				if (at < 0) return current;
				const next = current.slice();
				next[at] = withPatch(current[at]!, patch);
				return next;
			});
			setDetail((current) => (current && current.i === i ? withPatch(current, patch) : current));
			queue.enqueue(i, patch);
		},
		[queue],
	);

	// Closing the window with a save on its way would lose it: ask first.
	useEffect(() => {
		const onBeforeUnload = (event: BeforeUnloadEvent) => {
			if (!queue.busy && !editorDirty.current) return;
			event.preventDefault();
			event.returnValue = "";
		};
		window.addEventListener("beforeunload", onBeforeUnload);
		return () => window.removeEventListener("beforeunload", onBeforeUnload);
	}, [queue]);

	useEffect(() => {
		const pending = timers.current;
		return () => {
			window.clearTimeout(pending.saving);
			window.clearTimeout(pending.saved);
			window.clearTimeout(pending.note);
			window.clearTimeout(pending.arm);
		};
	}, []);

	// ------------------------------------------------------------- loading

	// (set below, once the list's state exists: the summary keeps the counts of the list on screen)
	const listStateRef = useRef<{ version: number | null } | null>(null);
	const loadRowsRef = useRef<((follow?: boolean) => Promise<void>) | null>(null);

	const reload = useCallback(async (): Promise<RunSummary | null> => {
		try {
			const next = await runSummary(dir);
			// The chips show the counts of the list on screen: a summary of another version of the list keeps them
			// until the list itself is read again (rows and counts together, ADR-056).
			const shownVersion = listStateRef.current?.version ?? null;
			setSummary((current) =>
				current && shownVersion !== null && next.version !== shownVersion && current.statusCounts
					? { ...next, statusCounts: current.statusCounts, issueCounts: current.issueCounts, reviewedCount: current.reviewedCount }
					: next,
			);
			if (shownVersion !== null && next.version != null && next.version !== shownVersion) void loadRowsRef.current?.(false);
			setPreparing(next.preparing ?? null);
			setLoadError(null);
			refreshReviewCount();
			return next;
		} catch (error) {
			setLoadError(errorMessage(error));
			return null;
		}
	}, [dir, refreshReviewCount]);

	useEffect(() => {
		void reload();
	}, [reload]);

	// While the batch's result files are being written (the run's finish, a files job, another window), the notice
	// follows the steps and goes when they end: the summary is asked again every 3 seconds (it said "checking the
	// batch" long after the files were written; final round headless check).
	const finishRunning = summary?.finish?.state === "running" || summary?.finish?.state === "reading" || summary?.finish?.state === "unknown";
	useEffect(() => {
		if (!finishRunning) return;
		const timer = window.setInterval(() => void reload(), 3000);
		return () => window.clearInterval(timer);
	}, [finishRunning, reload]);

	// The list (ADR-056 stage 2): the agent's index holds it; `rows` has a slot for every sheet of the list and is filled
	// a page at a time as rows come into view. Rows, total and counts are taken from one version of the list, and a page
	// from another version (a save, a bulk action, a reading folded in meanwhile) reads the list again whole.
	const listState = useRef({ seq: 0, key: "", version: null as number | null, loaded: new Set<number>(), loading: new Set<number>() });
	listStateRef.current = listState.current;
	const [failedPages, setFailedPages] = useState<ReadonlySet<number>>(new Set<number>());
	const shownRef = useRef({ first: 0, last: 0 });
	/** A move (J/K, Next) onto a row not fetched yet: opened when its page comes, never skipped. */
	const pendingMove = useRef<number | null>(null);

	const listFilter = useCallback((): SheetFilter => {
		const spec = FILTERS.find((item) => item.key === filter)!;
		return { status: spec.status, issue: spec.issue, q: query };
	}, [filter, query]);
	const listFilterRef = useRef(listFilter);
	listFilterRef.current = listFilter;

	/** A list request answered that the list is being prepared: the screen shows how far it got. */
	const listPreparing = useCallback((error: unknown): boolean => {
		if (!(error instanceof ListPreparing)) return false;
		setPreparing(error.progress);
		return true;
	}, []);

	/** Open the row at place `at` of the list (`list`: the list just read, before it is drawn). */
	const openAt = (at: number, list: Array<SheetRow | undefined> = rowsRef.current) => {
		const row = list[at];
		revealRef.current(at);
		if (row) {
			pendingMove.current = null;
			setSelectedIndex(row.i);
		} else {
			pendingMove.current = at;
			void fetchPageRef.current(Math.floor(at / PAGE_ROWS));
		}
	};
	const openAtRef = useRef(openAt);
	openAtRef.current = openAt;

	/** After the list was read again: the open sheet stays open; with `follow` (Enter, V, a bulk action), when it left
	 * the list the sheet now at its place opens (the next one), not the first row. */
	const keepOpen = (next: Array<SheetRow | undefined>, follow: boolean, count: number) => {
		const open = selectedRef.current;
		const at = open === null ? -1 : next.findIndex((row) => row?.i === open);
		if (at >= 0) {
			const openRow = next[at]!;
			setDetail((current) => (current && current.i === openRow.i ? { ...current, ...openRow } : current));
			return;
		}
		if (!count) {
			if (open !== null && follow) setSelectedIndex(null);
			return;
		}
		if (open === null) {
			openAtRef.current(Math.min(count - 1, Math.max(0, positionRef.current)), next);
			return;
		}
		void listPosition(dir, open, listFilterRef.current())
			.then((answer) => {
				if (answer.position >= 0) void fetchPageRef.current(Math.floor(answer.position / PAGE_ROWS)); // in the list, on another page
				else if (follow) openAtRef.current(Math.min(count - 1, Math.max(0, positionRef.current)));
			})
			.catch(() => void 0);
	};
	const keepOpenRef = useRef(keepOpen);
	keepOpenRef.current = keepOpen;

	/** Selected sheets no longer in the list leave the selection (silently, as a reload did). */
	const pruneSelection = (version: number) => {
		const ids = [...selectionRef.current.ids];
		if (!ids.length) return;
		void listMatch(dir, ids, listFilterRef.current())
			.then((answer) => {
				if (answer.version !== version || answer.items.length === ids.length) return;
				const keep = new Set(answer.items);
				setSelection((current) => ({ all: false, ids: new Set([...current.ids].filter((i) => keep.has(i))) }));
			})
			.catch(() => void 0);
	};
	const pruneRef = useRef(pruneSelection);
	pruneRef.current = pruneSelection;

	const loadRows = useCallback(
		async (follow = false) => {
			if (!summaryReady || preparingRef.current) return;
			const state = listState.current;
			const seq = ++state.seq;
			const since = savedEpoch.current;
			const params = listFilter();
			const key = JSON.stringify([filter, query]);
			const fresh = state.key !== key;
			setLoadingRows(true);
			// The pages in view (a new list starts at its top).
			const view = fresh ? { first: 0, last: 1 } : shownRef.current;
			const pages: number[] = [];
			for (let page = Math.floor(view.first / PAGE_ROWS); page <= Math.floor(Math.max(view.first, view.last - 1) / PAGE_ROWS); page++) pages.push(page);
			try {
				let answers: SheetsPage[] = [];
				for (let attempt = 0; ; attempt++) {
					answers = await Promise.all(pages.map((page) => listPage(dir, params, page * PAGE_ROWS, PAGE_ROWS)));
					if (seq !== state.seq) return;
					if (new Set(answers.map((answer) => answer.version)).size === 1) break; // one version of the list
					// Pages of different versions are never drawn together (review 4, F14): the list keeps changing, so
					// what is on screen stays and the list is read again in a moment.
					if (attempt >= 2) {
						window.setTimeout(() => void loadRowsRef.current?.(follow), 400);
						return;
					}
				}
				const head = answers[0];
				const next: Array<SheetRow | undefined> = new Array(head.total);
				for (const answer of answers) answer.sheets.forEach((row, k) => (next[answer.offset + k] = freshen(row, since)));
				state.key = key;
				state.version = head.version;
				state.loaded = new Set(pages.filter((page) => page * PAGE_ROWS < head.total));
				state.loading = new Set();
				setFailedPages(new Set<number>());
				if (fresh && tableRef.current) tableRef.current.scrollTop = 0;
				setRows(next);
				setTotal(head.total);
				setSummary((current) => (current ? withCounts(current, head) : current));
				keepOpenRef.current(next, follow, head.total);
				pruneRef.current(head.version);
			} catch (error) {
				if (seq !== state.seq) return;
				if (!listPreparing(error)) toast("error", "Sheets could not be loaded", errorMessage(error));
			} finally {
				if (seq === state.seq) setLoadingRows(false);
			}
		},
		[dir, filter, query, summaryReady, toast, freshen, listFilter, listPreparing],
	);

	loadRowsRef.current = loadRows;
	/** Ask the agent for the list again (sheets that no longer match the filter leave it). */
	const refreshRows = useCallback(() => void loadRowsRef.current?.(true), []);

	/** One page of the list, put in its slots; from another version of the list, the list is read again whole. */
	const fetchPage = useCallback(
		async (page: number) => {
			const state = listState.current;
			if (page < 0 || state.version === null || state.loading.has(page)) return;
			if (state.loaded.has(page)) {
				// Already here: a move waiting on a row of this page opens it.
				const target = pendingMove.current;
				const row = target !== null && Math.floor(target / PAGE_ROWS) === page ? rowsRef.current[target] : undefined;
				if (row) {
					pendingMove.current = null;
					setSelectedIndex(row.i);
				}
				return;
			}
			if (page * PAGE_ROWS >= rowsRef.current.length) return;
			const seq = state.seq;
			const since = savedEpoch.current;
			state.loading.add(page);
			try {
				const answer = await listPage(dir, listFilterRef.current(), page * PAGE_ROWS, PAGE_ROWS);
				if (seq !== state.seq) return;
				if (answer.version !== state.version) {
					void loadRowsRef.current?.(false);
					return;
				}
				state.loaded.add(page);
				setFailedPages((current) => {
					if (!current.has(page)) return current;
					const copy = new Set(current);
					copy.delete(page);
					return copy;
				});
				setRows((current) => {
					const copy = current.slice();
					answer.sheets.forEach((row, k) => (copy[answer.offset + k] = freshen(row, since)));
					return copy;
				});
				const target = pendingMove.current;
				if (target !== null && target >= answer.offset && target < answer.offset + answer.sheets.length) {
					pendingMove.current = null;
					setSelectedIndex(answer.sheets[target - answer.offset].i);
				}
			} catch (error) {
				if (seq !== state.seq) return;
				if (!listPreparing(error)) setFailedPages((current) => new Set(current).add(page));
			} finally {
				state.loading.delete(page);
			}
		},
		[dir, freshen, listPreparing],
	);
	const fetchPageRef = useRef(fetchPage);
	fetchPageRef.current = fetchPage;
	const retryPage = (page: number) => {
		setFailedPages((current) => {
			const copy = new Set(current);
			copy.delete(page);
			return copy;
		});
		void fetchPage(page);
	};

	// The list is being prepared: how far it got, every half second; then the summary and the list. Leaving the screen
	// stops a build started for it (the agent keeps nothing half-built).
	useEffect(() => {
		if (!preparing) return;
		let live = true;
		const timer = window.setInterval(() => {
			void listProgress(dir)
				.then((answer) => {
					if (!live) return;
					if (answer.preparing) setPreparing(answer.preparing);
					else {
						setPreparing(null);
						void reload().then(() => void loadRowsRef.current?.(true));
					}
				})
				.catch(() => void 0);
		}, 500);
		return () => {
			live = false;
			window.clearInterval(timer);
		};
	}, [dir, Boolean(preparing), reload]); // eslint-disable-line react-hooks/exhaustive-deps
	useEffect(() => {
		return () => {
			if (preparingRef.current) void cancelList(dir).catch(() => void 0);
		};
	}, [dir]);

	useEffect(() => {
		const timer = window.setTimeout(() => void loadRows(), query ? 220 : 0);
		return () => window.clearTimeout(timer);
	}, [loadRows, query]);

	useEffect(() => {
		if (selectedIndex === null) {
			setDetail(null);
			return;
		}
		let cancelled = false;
		const since = savedEpoch.current;
		runSheet(dir, selectedIndex)
			.then((answer) => ready(answer))
			.then((sheet) => {
				if (cancelled) return;
				detailTries.current = { i: null, n: 0 };
				setDetail(freshen(sheet, since));
				const requested = pendingColumn.current;
				pendingColumn.current = null;
				// The sheet opens at the first entry of its "Needs review because" list, the order Enter then
				// steps through (the filtered kind first: a sheet listed under "Unclear handwriting" may also
				// have an unread barcode).
				const kind = leadRef.current;
				const firstIssue = groupIssues(sheet.issues.filter((item) => item.col), kind)[0]?.items[0];
				// An OK sheet opens on the whole page, not where the last sheet was zoomed (owner, 1 November
				// 2026); a value cell clicked in the table still shows that field.
				const ok = sheet.status === "ok";
				if (requested) {
					setSelectedColumn(requested);
					setFocus({ column: requested, nonce: Date.now() });
				} else if (firstIssue && !ok) {
					setSelectedColumn(firstIssue.col);
					setFocus({ column: firstIssue.col, nonce: Date.now() });
				} else {
					setSelectedColumn(null);
					setFocus(ok ? { fit: true, nonce: Date.now() } : null);
				}
			})
			.catch((failure) => {
				if (cancelled) return;
				const error = listError(failure);
				// The list being updated as a reading or a finish step ends: the sheet the user opened is asked again by
				// itself until it is given (never left unopened, never an error said for a moment's refusal; WINDOW2
				// item 3). The table keeps its rows meanwhile (`folding`).
				if (error instanceof ListPreparing) listPreparing(error);
				const tries = detailTries.current.i === selectedIndex ? detailTries.current.n : 0;
				// While the list is being updated the tries follow that work (26 s at 1,09,080 sheets after a whole
				// reading); any other momentary refusal: about a minute.
				if (isMomentary(error) && tries < (error instanceof ListPreparing ? 750 : 60)) {
					detailTries.current = { i: selectedIndex, n: tries + 1 };
					window.setTimeout(() => !cancelled && setDetailRetry((value) => value + 1), 800);
					return;
				}
				toast("error", "Sheet could not be loaded", errorMessage(error));
			});
		return () => {
			cancelled = true;
		};
	}, [dir, selectedIndex, toast, freshen, sheetVersion, listPreparing, detailRetry]);

	// Only the rows in view are drawn when the list is long (lib/virtualRows.ts): the scroll position and
	// the view's height, and the header's and a row's height as drawn (measured below).
	const virtual = rows.length > VIRTUAL_FROM;
	const [view, setView] = useState({ top: 0, height: 800 });
	// Rows of a long list have one fixed height (ROW_HEIGHT, styles: .grid-table.virtual), measured as drawn all the
	// same: a row's real height must be exact, or the rows drawn drift from the rows in view (0.3 px a row is 800 px
	// by row 2,700; a web font that loads after the first measure did that).
	const [rowHeight, setRowHeight] = useState(ROW_HEIGHT);
	const [headHeight, setHeadHeight] = useState(30);
	const measureRows = useCallback(() => {
		const box = tableRef.current;
		const head = box?.querySelector("thead");
		const drawn = box?.querySelectorAll<HTMLElement>("tbody tr[data-sheet]");
		if (head) {
			const measured = head.getBoundingClientRect().height;
			if (measured > 0) setHeadHeight((current) => (Math.abs(measured - current) > 0.01 ? measured : current));
		}
		if (drawn && drawn.length >= 2) {
			const measured = (drawn[drawn.length - 1].getBoundingClientRect().bottom - drawn[0].getBoundingClientRect().top) / drawn.length;
			if (measured > 0) setRowHeight((current) => (Math.abs(measured - current) > 0.01 ? measured : current));
		}
	}, []);
	const viewFrame = useRef<number | null>(null);
	const readView = useCallback(() => {
		if (viewFrame.current !== null) return;
		viewFrame.current = window.requestAnimationFrame(() => {
			viewFrame.current = null;
			const box = tableRef.current;
			if (!box) return;
			setView((current) => (current.top === box.scrollTop && current.height === box.clientHeight ? current : { top: box.scrollTop, height: box.clientHeight }));
			measureRows();
		});
	}, [measureRows]);
	useEffect(() => {
		// A font that loads late changes the rows' height without a render: measure again then.
		let live = true;
		void document.fonts?.ready.then(() => live && readView());
		return () => {
			live = false;
		};
	}, [readView]);
	useEffect(() => {
		const box = tableRef.current;
		if (!box || typeof ResizeObserver === "undefined") return;
		const observer = new ResizeObserver(readView);
		observer.observe(box);
		return () => {
			observer.disconnect();
			if (viewFrame.current !== null) window.cancelAnimationFrame(viewFrame.current);
			viewFrame.current = null;
		};
	}, [readView]);
	useLayoutEffect(() => {
		if (virtual) measureRows();
	});
	const shown = virtual ? rowWindow(rows.length, view.top, view.height, rowHeight) : { first: 0, last: rows.length, before: 0, after: 0 };
	shownRef.current = { first: shown.first, last: shown.last };
	// The pages in view and around them: fetched as they come near (placeholders stand in meanwhile).
	useEffect(() => {
		if (!rows.length) return;
		const first = Math.max(0, shown.first - PREFETCH_ROWS);
		const last = Math.min(rows.length, shown.last + PREFETCH_ROWS);
		for (let page = Math.floor(first / PAGE_ROWS); page * PAGE_ROWS < last; page++) void fetchPage(page);
	}, [shown.first, shown.last, rows.length, fetchPage]);
	/** Scroll the table so row `index` of the list is in view (drawn or not). */
	const revealRow = (index: number) => {
		const box = tableRef.current;
		if (!box || index < 0 || index >= rows.length) return;
		if (!virtual) {
			const row = rows[index];
			if (row) box.querySelector<HTMLElement>(`[data-sheet="${row.i}"]`)?.scrollIntoView({ block: "nearest" });
			return;
		}
		const top = revealTop(index, box.scrollTop, box.clientHeight, headHeight, rowHeight);
		if (top !== null) box.scrollTop = top;
	};
	const revealRef = useRef(revealRow);
	revealRef.current = revealRow;
	/** Where a sheet is in the list, when its page is fetched (-1 otherwise). */
	const positionOf = (i: number | null): number => {
		if (i === null) return -1;
		for (const page of listState.current.loaded) {
			const end = Math.min(rows.length, (page + 1) * PAGE_ROWS);
			for (let at = page * PAGE_ROWS; at < end; at++) if (rows[at]?.i === i) return at;
		}
		return -1;
	};
	const positionOfRef = useRef(positionOf);
	positionOfRef.current = positionOf;
	const position = positionOf(selectedIndex);
	if (position >= 0) positionRef.current = position;

	/** J/K, the arrows and Next/Previous: the next row of the list (a row not fetched yet is waited for, never
	 * skipped). With the open sheet no longer in the list, J opens the sheet now at its place, K the one before. */
	const go = useCallback(
		(delta: number) => {
			const count = rowsRef.current.length;
			if (!count) return;
			const from = pendingMove.current ?? (position >= 0 ? position : null);
			const target = Math.min(count - 1, Math.max(0, from === null ? positionRef.current + (delta > 0 ? 0 : -1) : from + delta));
			openAtRef.current(target);
			void fetchPageRef.current(Math.floor(Math.min(count - 1, Math.max(0, target + Math.sign(delta) * (PAGE_ROWS / 2))) / PAGE_ROWS));
		},
		[position],
	);

	// Keyboard review (owner, 1 November 2026): Enter steps through the open sheet's problems, in the order
	// its "Needs review because" list shows them, then opens the next sheet; an answer's key (A, B, 1, 2…)
	// picks that answer and moves to the next problem.
	const problemColumns = (sheet: SheetDetail): string[] =>
		sheet.verified ? [] : [...new Set(groupIssues(sheet.issues.filter((item) => item.col), lead).flatMap((group) => group.items.map((item) => item.col)))];
	const currentColumn = (): string | null => {
		const columns = summary?.summary.columns ?? [];
		return selectedColumn && columns.includes(selectedColumn) ? selectedColumn : columns[0] ?? null;
	};
	const showColumn = (column: string) => {
		setSelectedColumn(column);
		setFocus({ column, nonce: Date.now() });
	};
	/** Enter: the next problem (Shift+Enter: the one before); with none left after this one, the next sheet. */
	const stepProblem = (back: boolean) => {
		if (!detail) return;
		const problems = problemColumns(detail);
		const at = problems.indexOf(currentColumn() ?? "");
		const next = back ? (at > 0 ? problems[at - 1] : at < 0 ? problems[problems.length - 1] : undefined) : at >= 0 ? problems[at + 1] : problems[0];
		if (next) showColumn(next);
		else if (!back) {
			go(1);
			// A sheet put right leaves a filtered list once the list is asked for again.
			void queue.idle().then(refreshRows);
		}
	};
	/** An answer's key on a bubble column: one answer is set and the next problem shown; on a
	 * question that takes several answers the key adds or removes that one. False: not an answer here. */
	const answerKey = (key: string): boolean => {
		if (!detail || !summary) return false;
		const column = currentColumn();
		const options = column ? columnOptions(summary.overlay, column) : null;
		const option = options?.values.find((value) => value.length === 1 && value.toUpperCase() === key.toUpperCase());
		if (!column || !options || !option) return false;
		const value = detail.values[column] ?? "";
		const next = options.multi ? toggleOption(option, options, parseMarked(value, options.values)) : option;
		if (next !== value) saveSheet(detail.i, { values: { [column]: next } });
		if (!options.multi) {
			const problems = problemColumns(detail);
			const at = problems.indexOf(column);
			if (at >= 0 && problems[at + 1]) showColumn(problems[at + 1]);
		}
		return true;
	};

	/** The Intelligence switch (in-house; owner, 1 November 2026): the review, the status, grading and the
	 * result files show the marking rules' answers (on) or the ordinary reading (off); the agent writes the
	 * files again (4 November 2026). Saves land first. */
	const switchIntelligence = async (on: boolean) => {
		setSwitchingIntelligence(true);
		try {
			await queue.idle();
			const switched = await setRunIntelligence(dir, on);
			await reload(); // the list is prepared again in the other reading (with its progress)
			refreshRows();
			setSheetVersion((version) => version + 1);
			// The result files in that reading: a job with progress on the Save result files button, as Save order (ADR-056).
			const result = switched.job ? await writeIntelligenceFiles(switched.job.id) : (switched as unknown as FilesResult);
			if (!result) return;
			if (result.filesNotWritten) {
				// The switch is made; its files could not be written (review F1): said, and Results keeps saying it.
				toast("info", on ? "Intelligence on" : "Intelligence off", result.filesNotWritten);
				return;
			}
			const names = writtenNames(result.files ?? {});
			const held = on ? "the intelligent answers" : "the standard reading";
			if (result.fileWarnings?.length) toast("error", "A result file was not updated", result.fileWarnings.map(sentence).join(" "));
			else if (names.length) toast("success", on ? "Intelligence on" : "Intelligence off", `${listWords(names)} now ${names.length === 1 ? "holds" : "hold"} ${held}.`);
			if (result.accessWarning) toast("error", "Access database was not created", sentence(result.accessWarning));
		} catch (error) {
			toast("error", "Intelligence could not be switched", errorMessage(error));
		} finally {
			setSwitchingIntelligence(false);
		}
	};

	/** "Save readings" (in-house; owner, 4 November 2026): the batch in the answers and file types ticked, as new files. */
	const saveReadings = async (readings: Reading[], formats: Array<"xlsx" | "csv">) => {
		setSavingReadings(true);
		try {
			await queue.idle(); // the files must include the edit made a moment ago
			const result = await exportRunReadings(dir, readings, formats);
			setReadingsOpen(false);
			toast("success", `Saved ${plural(result.files.length, "file")}`, `Beside the result files, as ${listWords(result.names.map((name) => `“${name}”`))}.`, {
				label: "Open folder",
				onClick: () => void openRunPath(dir, "folder").catch((error) => toast("error", "Could not open the folder", errorMessage(error))),
			});
		} catch (error) {
			toast("error", "Readings not saved", errorMessage(error));
		} finally {
			setSavingReadings(false);
		}
	};

	/** V and the Verified button: the sheet may then leave a filtered list, so the list is asked for again. */
	const toggleVerified = () => {
		if (!detail) return;
		saveSheet(detail.i, { values: {}, verified: !detail.verified });
		void queue.idle().then(refreshRows);
	};

	// ----------------------------------------------------------- selection

	// Every selection is a set of sheet numbers; "every sheet of the list" is the list's numbers at the click (C1).
	const selectionCount = selection.ids.size;
	const checkedOnPage = selection.ids.size;
	const allOnPageChecked = total > 0 && checkedOnPage >= total;

	const clearSelection = useCallback(() => {
		setSelection(NO_SELECTION);
		anchorRef.current = null;
	}, []);

	/** The list changed since the screen read it: nothing was selected; the list is read again and the user is told
	 * to select again (no sheet of a list the user did not see is ever selected; review 4, F2). */
	const listMoved = useCallback((error: unknown): boolean => {
		if (!(error instanceof ListChanged)) return false;
		setSelection(NO_SELECTION);
		anchorRef.current = null;
		void loadRowsRef.current?.(false);
		window.clearTimeout(timers.current.note);
		setSelectionNote("The list changed while you were selecting. Select the sheets again.");
		timers.current.note = window.setTimeout(() => setSelectionNote(null), 5000);
		return true;
	}, []);

	/** The header box and Ctrl+A: every sheet of the list the screen shows, as its numbers (that list, never a newer one). */
	const selectAllOnPage = useCallback(() => {
		if (!rowsRef.current.length) return;
		void listIds(dirRef.current, listFilterRef.current(), 0, -1, listState.current.version)
			.then((answer) => setSelection({ all: false, ids: new Set(answer.items) }))
			.catch((error) => !listPreparing(error) && !listMoved(error) && toast("error", "Sheets could not be selected", errorMessage(error)));
	}, [toast, listPreparing, listMoved]);

	/** Click toggles one sheet; Shift+click sets every sheet between the last click and this one. */
	const toggleRow = useCallback(
		(i: number, range: boolean) => {
			const current = selectionRef.current;
			const turnOn = !current.ids.has(i);
			const anchor = anchorRef.current;
			anchorRef.current = i;
			const apply = (numbers: number[]) =>
				setSelection((now) => {
					const ids = new Set(now.ids);
					numbers.forEach((number) => (turnOn ? ids.add(number) : ids.delete(number)));
					return { all: false, ids };
				});
			const from = range && anchor !== null ? positionOfRef.current(anchor) : -1;
			const to = from >= 0 ? positionOfRef.current(i) : -1;
			if (from < 0 || to < 0) {
				apply([i]);
				return;
			}
			const low = Math.min(from, to);
			const high = Math.max(from, to);
			const list = rowsRef.current;
			const known: number[] = [];
			for (let at = low; at <= high; at++) {
				const row = list[at];
				if (!row) break;
				known.push(row.i);
			}
			if (known.length === high - low + 1) apply(known);
			else
				// Resolved against the list the user saw (its version): a list that changed since selects nothing.
				void listIds(dirRef.current, listFilterRef.current(), low, high - low + 1, listState.current.version)
					.then((answer) => apply(answer.items))
					.catch((error) => !listPreparing(error) && !listMoved(error) && toast("error", "Sheets could not be selected", errorMessage(error)));
		},
		[toast, listPreparing, listMoved],
	);

	const showSelectionNote = (text: string) => {
		window.clearTimeout(timers.current.note);
		setSelectionNote(text);
		timers.current.note = window.setTimeout(() => setSelectionNote(null), 5000);
	};

	/** A new filter or search shows other sheets: nothing hidden may stay selected. */
	const dropSelection = () => {
		const current = selectionRef.current;
		const count = current.ids.size;
		if (!count) return;
		clearSelection();
		showSelectionNote(`${plural(count, "sheet")} ${count === 1 ? "was" : "were"} unselected because the list changed.`);
	};

	const changeFilter = (key: FilterKey) => {
		if (key === filter) return;
		dropSelection();
		setFilter(key);
		// The open sheet stays open when the new list has it: show its issue of that kind.
		const kind = filterIssue(key);
		const target = kind ? detail?.issues.find((item) => item.col && item.code === kind) : undefined;
		if (target) {
			setSelectedColumn(target.col);
			setFocus({ column: target.col, nonce: Date.now() });
		}
	};

	const changeQuery = (value: string) => {
		if (value === query) return;
		dropSelection();
		setQuery(value);
	};

	const currentFilter = (): SheetFilter => {
		const spec = FILTERS.find((item) => item.key === filter)!;
		return { status: spec.status, issue: spec.issue, q: query.trim() || undefined };
	};

	// The selected sheets in the list's order (run order: sheet numbers ascending).
	const selectionPayload = (): { items: number[] } & SheetSelection => ({ items: [...selection.ids].sort((a, b) => a - b) });
	void currentFilter;

	// Stable callbacks for the memoised rows (a click on one row re-renders only that row).
	const rowActionsRef = useRef<RowActions>(null!);
	rowActionsRef.current = {
		open: (i) => {
			pendingMove.current = null; // a click wins over a move still waiting for its row
			if (i === selectedRef.current && detail?.i === i && detail.status === "ok") setFocus({ fit: true, nonce: Date.now() });
			setSelectedIndex(i);
		},
		openCell: (i, column) => {
			pendingMove.current = null;
			if (i !== selectedRef.current) pendingColumn.current = column;
			setSelectedIndex(i);
			setSelectedColumn(column);
			setFocus({ column, nonce: Date.now() });
		},
		check: toggleRow,
	};
	const rowActions = useMemo<RowActions>(
		() => ({
			open: (i) => rowActionsRef.current.open(i),
			openCell: (i, column) => rowActionsRef.current.openCell(i, column),
			check: (i, range) => rowActionsRef.current.check(i, range),
		}),
		[],
	);

	// ---------------------------------------------------------- bulk actions

	const afterBulk = (_result: RunCounts) => {
		// The counts come back with the list read again (rows and counts from one version).
		refreshRows();
		refreshReviewCount();
	};

	const undoBulk = async (token: string) => {
		try {
			await queue.idle();
			const result = await undoBulkEdit(dir, token);
			afterBulk(result);
			toast("success", "Undone", `${plural(result.changed, "sheet")} ${result.changed === 1 ? "is" : "are"} back as before.`);
		} catch (error) {
			toast("error", "Could not undo", errorMessage(error));
		}
	};

	const announceBulk = (action: BulkAction, result: BulkResult, values?: Record<string, string>) => {
		const column = values ? Object.keys(values)[0] : "";
		const unchanged = result.matched - result.changed;
		const one = result.matched === 1;
		if (!result.changed) {
			const nothing: Record<BulkAction, string> = {
				verify: one ? "The selected sheet is already verified." : `All ${plural(result.matched, "selected sheet")} are already verified.`,
				unverify: one ? "The selected sheet is not verified." : "None of the selected sheets is verified.",
				set: one ? `The selected sheet already has this ${column}.` : `Every selected sheet already has this ${column}.`,
				revert: one ? "The selected sheet has no corrections." : "None of the selected sheets has corrections.",
			};
			toast("info", "Nothing to change", nothing[action]);
			return;
		}
		const sheets = plural(result.changed, "sheet");
		const title: Record<BulkAction, string> = {
			verify: `${sheets} marked verified`,
			unverify: `${sheets} marked not verified`,
			set: `${column} set on ${sheets}`,
			revert: `Corrections reverted on ${sheets}`,
		};
		const was = unchanged === 1 ? "was" : "were";
		const rest: Record<BulkAction, string> = {
			verify: `${plural(unchanged, "other sheet")} already ${was} verified.`,
			unverify: `${plural(unchanged, "other sheet")} ${was} not verified.`,
			set: `${plural(unchanged, "other sheet")} already had this value.`,
			revert: `${plural(unchanged, "other sheet")} had no corrections.`,
		};
		toast("success", title[action], unchanged ? rest[action] : undefined, result.undo ? { label: "Undo", onClick: () => void undoBulk(result.undo!) } : undefined);
	};

	const runBulk = async (action: BulkAction, values?: Record<string, string>): Promise<boolean> => {
		if (!selectionCount || bulkBusy) return false;
		const payload = selectionPayload();
		setBulkBusy(action);
		try {
			await queue.idle(); // single edits first, in the order they were made
			const result = await bulkEditSheets(dir, payload, action, values);
			afterBulk(result);
			announceBulk(action, result, values);
			return true;
		} catch (error) {
			const failed: Record<BulkAction, string> = {
				verify: "Sheets were not marked verified",
				unverify: "Sheets were not marked not verified",
				set: "The value was not set",
				revert: "Corrections were not reverted",
			};
			toast("error", failed[action], errorMessage(error));
			return false;
		} finally {
			setBulkBusy(null);
		}
	};

	const revertSelected = async () => {
		const count = selectionCount;
		const ok = await confirm({
			title: `Revert corrections on ${plural(count, "sheet")}?`,
			body: "Values typed by a reviewer go back to what was read from the scan, and verified marks are removed. You can undo this right after.",
			confirmLabel: "Revert corrections",
			danger: true,
		});
		if (ok) void runBulk("revert");
	};

	const exportSelected = async () => {
		if (!selectionCount || bulkBusy) return;
		const payload = selectionPayload();
		setBulkBusy("export");
		try {
			await queue.idle();
			const result = await exportSelectedSheets(dir, payload);
			const file = baseName(result.files.xlsx);
			toast("success", `Exported ${plural(result.count, "sheet")}`, `Excel and CSV saved beside the result files as “${result.name}”.`, {
				label: "Open",
				onClick: () => void openRunPath(dir, "xlsx", { file }).catch((error) => toast("error", "Could not open the file", errorMessage(error))),
			});
		} catch (error) {
			toast("error", "Export failed", errorMessage(error));
		} finally {
			setBulkBusy(null);
		}
	};

	const copyFileNames = async () => {
		if (!selectionCount || bulkBusy) return;
		setBulkBusy("copy");
		try {
			const names = (await listNames(dir, selectionPayload().items)).files;
			void runSheetFiles;
			await copyText(names.join("\n"));
			toast("success", `Copied ${plural(names.length, "file name")}`, "One per line, ready to paste.");
		} catch (error) {
			toast("error", "File names were not copied", errorMessage(error));
		} finally {
			setBulkBusy(null);
		}
	};

	// ------------------------------------------------------- other actions

	/** Save a new order of the result columns (and, ticked, the template's), then show it (owner, 1 November 2026).
	 * Since 10 November 2026 CRATOR's own columns move too and columns can be renamed in the files (agents that send
	 * ``resultColumns``; an older agent orders the template's columns only). */
	const saveColumnOrder = async (rows: ResultColumn[], template: boolean) => {
		setOrdering(true);
		try {
			await queue.idle(); // the files must include the edit made a moment ago
			const columns = rows.filter((row) => !row.fixed).map((row) => row.name);
			const result = summary?.resultColumns
				? await orderRunColumns(dir, columns, template, toLayout(rows), titlesOf(rows), hiddenOf(rows), true)
				: await orderRunColumns(dir, columns, template);
			setOrderOpen(false);
			setOrdering(false);
			const where = result.template.saved ? ` The template “${result.template.name}” uses it for the next batches.` : "";
			if (template && !result.template.saved && result.template.reason) toast("info", "Template not changed", result.template.reason);
			if (result.busy) {
				toast("info", "Column order saved", `${result.busy}${where}`);
				return;
			}
			// The order is saved; the files in that order are written by a job with progress on Save result files (ADR-056).
			const written: FilesResult | null = result.job ? await writeOrderedFiles(result.job.id) : result;
			if (!written) return;
			if (written.filesNotWritten) {
				toast("info", "Column order saved", `${written.filesNotWritten}${where}`);  // the order is kept (review F1)
				return;
			}
			const names = writtenNames(written.files ?? {});
			const out = rows.filter((row) => row.hidden).map((row) => row.title || row.name);
			const leftOut = out.length ? ` Left out of the files: ${out.join(", ")}.` : "";
			toast("success", "Column order saved", `${listWords(names)} ${names.length === 1 ? "lists" : "list"} the columns in the new order.${leftOut}${where}`);
			if (written.fileWarnings?.length) toast("error", "A result file is open in another program", written.fileWarnings.join(" "));
			if (written.accessWarning) toast("error", "Access database was not created", sentence(written.accessWarning));
		} catch (error) {
			toast("error", "Column order not saved", errorMessage(error));
		} finally {
			setOrdering(false);
			void reload();
		}
	};

	/** The files in the reading the Intelligence switch chose, written by the job; null (said) when the job failed. */
	const writeIntelligenceFiles = async (jobId: string) => {
		setExporting(true);
		try {
			return await followFilesJob(jobId, setExportProgress);
		} catch (error) {
			toast("error", "Intelligence switched; the result files were not written", `${sentence(errorMessage(error))} Click Save result files to write the files in this reading.`);
			return null;
		} finally {
			setExporting(false);
			setExportProgress("");
		}
	};

	/** The files of a Column order just saved, written by the job; null (said) when the job failed: the order stays. */
	const writeOrderedFiles = async (jobId: string) => {
		setExporting(true);
		try {
			return await followFilesJob(jobId, setExportProgress);
		} catch (error) {
			toast("error", "Column order saved; the result files were not written", `${sentence(errorMessage(error))} The new order is kept: click Save result files to write the files in it.`);
			return null;
		} finally {
			setExporting(false);
			setExportProgress("");
		}
	};

	const doExport = async () => {
		setExporting(true);
		// Refresh every file this run already has (plus the formats chosen in
		// Settings), so no stale Excel/Access file is left behind.
		const files = summary?.files ?? {};
		const formats = Array.from(new Set(["csv", ...prefs.formats, ...(files.xlsx ? ["xlsx"] : []), ...(files.accdb ? ["accdb"] : [])]));
		try {
			await queue.idle(); // the files must include the edit made a moment ago
			// A job with progress (ADR-056): the files of a big batch take a while; the button says how far it got.
			const result = await writeResultFiles(dir, formats, setExportProgress);
			const names = writtenNames(result.files ?? {});
			const include = `${listWords(names)} now ${names.length === 1 ? "includes" : "include"} every correction`;
			if (result.fileWarnings?.length) {
				// A file open in another program kept its contents; the others were written (ADR-056).
				toast("error", "A result file is open in another program", `${result.fileWarnings.join(" ")}${names.length ? ` ${include}.` : ""}`);
			} else if (result.accessWarning) {
				// As the finished-run panel says it; an Access file from before is left as it was.
				toast("error", "Access database was not created", `${sentence(result.accessWarning)} ${include}${files.accdb ? "; the Access database in the folder is the older one" : ""}.`);
			} else toast("success", "Result files updated", `${include}.`);
			void reload();
		} catch (error) {
			toast("error", "Export failed", errorMessage(error));
		} finally {
			setExporting(false);
			setExportProgress("");
		}
	};

	// A handwriting reading runs in the agent. The screen follows it while it is
	// open, also one that started before it opened; leaving the screen stops
	// following, not the reading.
	const alive = useRef(false);
	const hwFollow = useRef(0);
	const hwStarting = useRef(false);
	useEffect(() => {
		alive.current = true;
		return () => {
			alive.current = false;
		};
	}, []);

	/** Follow a handwriting job to its end (progress on the button and the bar), then refresh and say how it ended. */
	const followHandwriting = async (started: Job) => {
		const token = ++hwFollow.current; // a newer follow of the same reading takes over
		const stopped = () => !alive.current || hwFollow.current !== token;
		setHwJob(started);
		let finished: Job | null;
		try {
			finished = await followJob(
				started.id,
				(job) => {
					if (!stopped()) setHwJob(job);
				},
				800,
				stopped,
			);
		} catch (error) {
			if (stopped()) return;
			setHwJob(null);
			setHwStopping(false);
			toast("error", "Lost track of the handwriting reading", errorMessage(error));
			void reload();
			return;
		}
		if (!finished) return;
		setHwStopping(false);
		if (finished.state === "done") {
			const result = (finished.result ?? {}) as Partial<Extract<HandwritingJobResult, { kept: number }>>;
			setImageVersion((value) => value + 1);
			refreshRows();
			const next = await reload();
			const failed = next?.handwriting?.failed ?? 0;
			const kept = result.kept ?? 0;
			const keptNote = kept ? ` ${plural(kept, "sheet")} kept ${kept === 1 ? "its" : "their"} earlier values because reading ${kept === 1 ? "it" : "them"} again failed.` : "";
			const access = result.accessWarning ?? null;
			// The reading is saved; files that could not be written are said, and Results keeps saying it (review F1).
			const notWritten = (result as { filesNotWritten?: string }).filesNotWritten;
			const updated = notWritten
				? `The handwriting columns were updated. ${notWritten}`
				: access
					? `The handwriting columns, ${listWords(writtenNames(result.files ?? {}))} were updated.`
					: "The handwriting columns and result files were updated.";
			if (failed) toast("info", "Handwriting read", `It could not be read on ${plural(failed, "sheet")}. Retry handwriting tries ${failed === 1 ? "it" : "them"} again.${keptNote}`);
			else toast(kept ? "info" : "success", "Handwriting read", `${updated}${keptNote}`);
			if (access) toast("error", "Access database was not created", `${sentence(access)}${next?.files.accdb ? " The Access database in the folder is the older one, without the handwriting." : ""}`);
			return;
		}
		// A reading that stopped part-way keeps what it read: the button then says what is left.
		const next = await reload();
		if (finished.state === "error") {
			toast("error", "Handwriting reading failed", finished.error ?? "");
		} else if (finished.state === "cancelled") {
			const hw = next?.handwriting;
			const left = hw ? hw.missing + hw.failed : 0;
			const note = hw && handwritingOffer(hw) === "continue" ? `Sheets read so far are kept. Continue reading handwriting ${left ? `reads the ${plural(left, "sheet")} left` : "adds them to the results"}.` : "The results were not changed.";
			toast("info", "Handwriting reading stopped", note);
		}
	};
	const followRef = useRef(followHandwriting);
	followRef.current = followHandwriting;

	// A reading started before this screen opened (or from another window): show it here too.
	useEffect(() => {
		let cancelled = false;
		runHandwritingJob(dir)
			.then(({ job }) => {
				if (!cancelled && job && (job.state === "running" || job.state === "queued")) void followRef.current(job);
			})
			.catch(() => undefined);
		return () => {
			cancelled = true;
		};
	}, [dir]);

	/**
	 * Reads the handwriting not read yet (and retries failures), or every sheet with `again`; `engine`
	 * chooses the reader (it becomes the batch's reader): "template" reads each box as set in the
	 * template (the boxes set to AI with AI, the boxes set to Offline offline), "local" everything offline.
	 */
	const readHandwriting = async (again = false, engine?: "local" | "template" | "ai-unsure", resend = false) => {
		if (hwStarting.current) return; // the second click of a double click
		hwStarting.current = true;
		let job: Job;
		try {
			job = await startRunHandwriting(dir, prefs.infoThreads, prefs.formats, again, engine, resend);
		} catch (error) {
			if (isLicenceBlocked(error)) return;
			// Already running (started from another window): follow that reading instead.
			const running = await runHandwritingJob(dir).then((answer) => answer.job, () => null);
			if (running && (running.state === "running" || running.state === "queued")) void followHandwriting(running);
			else toast("error", "Could not start handwriting reading", errorMessage(error));
			return;
		} finally {
			hwStarting.current = false;
		}
		setHwStopArmed(false);
		window.clearTimeout(timers.current.arm);
		timers.current.arm = window.setTimeout(() => setHwStopArmed(true), STOP_ARM_MS);
		await followHandwriting(job);
	};

	/**
	 * A send that would ask AI again about sheets that already have its answers (ADR-071): the agent says what AI already
	 * read, how many sheets would go and about what that costs; the question's default is Cancel. `send` runs only on a yes,
	 * and its request says resend: true (the agent refuses a re-send without it). An agent that finds no AI answer after all
	 * (the screen was older than the run) gets the ordinary question (`ordinary`).
	 */
	const confirmResend = async (what: AiResendWhat, send: () => void, ordinary: () => void) => {
		let plan;
		try {
			plan = await getAiResend(dir, what);
		} catch (error) {
			toast("error", "Could not work out what would be sent to AI", errorMessage(error));
			return;
		}
		if (!plan.already) {
			ordinary();
			return;
		}
		const question = resendQuestion(plan);
		const ok = await confirm({
			title: question.title,
			body: (
				<div className="col gap-2">
					{question.lines.map((line) => (
						<p key={line}>{line}</p>
					))}
				</div>
			),
			confirmLabel: question.confirmLabel,
			danger: question.danger,
		});
		if (ok) send();
	};

	/** The sheets the run's finished batch could not read (ADR-071): they have no AI answer; read at once, nothing else. */
	const readFailed = async (failed: NonNullable<AiBatch["failedRead"]>) => {
		const words = failedWords(failed);
		const ok = await confirm({
			title: `Read ${failed.sheets === 1 ? "the sheet" : `the ${formatNumber(failed.sheets)} sheets`} AI could not read?`,
			body: (
				<div className="col gap-2">
					<p>{words.line}</p>
					<p>
						{failed.sheets === 1 ? "It has" : "They have"} no AI answer yet: {failed.sheets === 1 ? "it is" : "they are"} read with AI now, at once and at the full price (about ₹{formatNumber(failed.costInr)}). No other sheet is sent.
					</p>
				</div>
			),
			confirmLabel: words.button.replace(/ \(about .*\)$/, ""),
		});
		if (!ok) return;
		setSendingBatch(true);
		try {
			const answer = await startAiBatch(dir, prefs.infoThreads, prefs.formats, { failed: true });
			setAiBatch(answer.batch);
		} catch (error) {
			if (!isLicenceBlocked(error)) toast("error", "Could not read those sheets with AI", errorMessage(error));
		} finally {
			setSendingBatch(false);
		}
	};

	const confirmAiUnsure = async (hw: RunHandwriting) => {
		const boxes = hw.unsureBoxes ?? 0;
		const sheets = hw.unsureSheets ?? 0;
		if (!boxes || !sheets) return;
		if (summary?.aiDone) {
			void confirmResend("unsure", () => void readHandwriting(false, "ai-unsure", true), () => void askAiUnsure(boxes, sheets));
			return;
		}
		await askAiUnsure(boxes, sheets);
	};

	const askAiUnsure = async (boxes: number, sheets: number) => {
		const ok = await confirm({
			title: `Read ${formatNumber(boxes)} unsure handwriting ${boxes === 1 ? "box" : "boxes"} with AI?`,
			body: (
				<div className="col gap-2">
					<p>This sends {plural(sheets, "AI request")} (one per sheet with unsure boxes), paid by the AI key&apos;s account.</p>
					<p>On those sheets AI reads every value of the boxes set to AI, the sure ones too (the request is paid for anyway), and its readings are kept; boxes set to Offline and boxed fields send only their unsure values. AI sees the whole handwriting box, so writing that ran past a value's own box is read too. What AI is unsure of, or reads not in its form, stays flagged; where AI reads nothing in a box with writing, the offline reading stays, flagged. A box AI finds empty, where nothing (or only a mark) was read offline, is left blank and no longer flagged. Values you corrected are kept.</p>
				</div>
			),
			confirmLabel: "Read with AI",
		});
		if (ok) void readHandwriting(false, "ai-unsure");
	};

	const offerAiUnsure = (hw: RunHandwriting) => {
		if (ai.configured) void confirmAiUnsure(hw);
		else {
			afterAiKey.current = () => void confirmAiUnsure(hw);
			setAiKeyOpen(true);
		}
	};

	/** Send the batch to AI in a Google batch (half price; owner, 9 November 2026): every sheet's boxes set to
	 * AI go to Google, which answers later; CRATOR asks every 30 seconds while it reads and then writes the result files. */
	const confirmAiBatch = async (hw: RunHandwriting) => {
		if (summary?.aiDone) {
			void confirmResend("batch", () => void sendAiBatch(true), () => void askAiBatch(hw));
			return;
		}
		await askAiBatch(hw);
	};

	const askAiBatch = async (hw: RunHandwriting) => {
		const names = hw.aiBoxes ?? [];
		const ok = await confirm({
			title: "Send this batch to AI in a Google batch?",
			body: (
				<div className="col gap-2">
					<p>
						Every sheet&apos;s handwriting boxes set to AI{names.length ? ` (${quoteNames(names)})` : ""} go to Google in one batch, at half the price of reading them now; boxes set to Offline send only their unsure values. Values you corrected and verified sheets are not sent.
					</p>
					<p>
						Google answers within minutes to hours (at most a day). CRATOR asks every 30 seconds while it reads, lays AI&apos;s answers over the offline readings as each part comes in, and writes the result files again when all are in. A mobile number AI reads differently from a sure offline reading keeps AI&apos;s reading and is flagged, with the offline reading in its note. Sheets Google cannot answer are read at once, at the full price.
					</p>
				</div>
			),
			confirmLabel: "Send to Google",
		});
		if (!ok) return;
		await sendAiBatch(false);
	};

	/** `resend`: confirmed for a run that already has AI's answers (ADR-071); the first send's request is as before. */
	const sendAiBatch = async (resend: boolean) => {
		setSendingBatch(true);
		try {
			const answer = await startAiBatch(dir, prefs.infoThreads, prefs.formats, resend ? { resend: true } : undefined);
			setAiBatch(answer.batch);
		} catch (error) {
			if (!isLicenceBlocked(error)) toast("error", "Could not send the batch to AI", errorMessage(error));
		} finally {
			setSendingBatch(false);
		}
	};

	const offerAiBatch = (hw: RunHandwriting) => {
		if (ai.configured) void confirmAiBatch(hw);
		else {
			afterAiKey.current = () => void confirmAiBatch(hw);
			setAiKeyOpen(true);
		}
	};

	/** The batch's AI answers arrived (or it was cancelled): the readings and the result files changed. */
	const aiBatchFinished = (batch: AiBatch) => {
		setImageVersion((value) => value + 1);
		refreshRows();
		void reload();
		if (batch.state === "done") toast("success", "AI's answers are in", doneText(batch));
		else if (batch.state === "cancelled") toast("info", "AI batch cancelled", batch.message);
		else if (batch.state === "nothing") toast("info", "Nothing was sent to AI", batch.message);
		for (const warning of batch.warnings) toast("error", "The result files were not all written", warning);
	};


	/** Stop reading. The agent keeps what a stopped reading read (a "read again" is put back as it was); the follow then says what is left. */
	const stopHandwriting = async () => {
		if (!hwJob || hwJob.state !== "running" || hwStopping || !hwStopArmed) return;
		setHwStopping(true);
		try {
			await cancelJob(hwJob.id);
		} catch (error) {
			setHwStopping(false);
			toast("error", "Could not stop the reading", errorMessage(error));
		}
	};

	/**
	 * Read the boxes set to AI with AI, or read all handwriting again offline: one dialog for
	 * **Read with AI** (the AI line) and the menu's **Read …** items. "again" only where values exist.
	 * `engine`: "template" (the boxes set to AI with AI; the boxes set to Offline are read offline
	 * again), "local" (everything offline), or none = the batch's reader (an older agent).
	 */
	const confirmReading = async (hw: RunHandwriting, engine?: "local" | "template") => {
		// ADR-071: every sheet read again with AI, on a run that already has AI's answers: the agent's count and cost first.
		const paidAgain = engine === "template" ? !hw.aiBoxes || hw.aiBoxes.length > 0 : !engine && hw.engines.includes("gemini");
		if (summary?.aiDone && paidAgain && (hw.read || hw.done + hw.failed > 0)) {
			void confirmResend("template", () => void readHandwriting(true, engine, true), () => void askReading(hw, engine));
			return;
		}
		await askReading(hw, engine);
	};

	const askReading = async (hw: RunHandwriting, engine?: "local" | "template") => {
		const counts = summary?.summary.counts ?? { total: hw.sheets, error: 0 };
		const aiOnly = (hw.aiOnly ?? []).map((zone) => zone.name);
		// An older agent does not name the boxes set to AI: the dialog then says it without counting them.
		const setToAi = hw.aiBoxes ?? null;
		const offlineBoxes = setToAi ? Math.max(0, (hw.total ?? hw.zones) - setToAi.length) : 0;
		const boxes = engine === "local" ? hw.offline ?? hw.zones : hw.zones;
		const hasValues = hw.read || hw.done + hw.failed > 0;
		const again = hasValues ? " again" : "";
		const reader = engine === "local" ? "offline" : `with ${handwritingEngines(hw)}`;
		const paid = engine === "template" ? !setToAi || setToAi.length > 0 : !engine && hw.engines.includes("gemini");
		const ok = await confirm({
			// "with AI" without "again": the boxes set to AI may never have been read with AI (left blank offline).
			title: engine === "template" ? "Read the boxes set to AI with AI?" : `Read ${hasValues ? "all handwriting again" : "handwriting"} ${reader}?`,
			body: (
				<div className="col gap-2">
					{engine === "template" && !setToAi ? (
						<p>
							Reads the handwriting boxes on all {plural(counts.total, "sheet")} as set in the template: the boxes set to AI with AI, and the boxes set to Offline offline, on this computer.
							{hasValues ? " Any values read before are replaced; a sheet whose new reading fails keeps its earlier values." : ""} Bubbles are not read again, and values you corrected are kept.
						</p>
					) : engine === "template" && setToAi ? (
						<p>
							Reads {setToAi.length === 1 ? "the box set to AI" : `the ${formatNumber(setToAi.length)} boxes set to AI`} ({quoteNames(setToAi)}) with AI on all {plural(counts.total, "sheet")}
							{offlineBoxes > 0 ? `, and ${offlineBoxes === 1 ? "the box set to Offline" : `the ${formatNumber(offlineBoxes)} boxes set to Offline`} offline, on this computer` : ""}, as set in the template.
							{hasValues ? " Any values read before are replaced; a sheet whose new reading fails keeps its earlier values." : ""} Bubbles are not read again, and values you corrected are kept.
						</p>
					) : (
						<p>
							Reads {boxesPhrase(boxes)} on all {plural(counts.total, "sheet")}
							{again} {engine === "local" ? "offline, on this computer" : reader}.
							{hasValues ? " It replaces the values read before; a sheet whose new reading fails keeps its earlier values." : ""} Bubbles are not read again, and values you corrected are kept.
						</p>
					)}
					{engine === "local" && aiOnly.length > 0 && (
						<p>
							{quoteNames(aiOnly)} {aiOnly.length === 1 ? "holds" : "hold"} several values, which only AI can read: {aiOnly.length === 1 ? "it keeps the values it has" : "they keep the values they have"}.
						</p>
					)}
					{paid ? (
						<p>
							This sends up to {plural(aiRequests(counts), "AI request")} (one per sheet), paid by the AI key's account.{engine === "template" && hw.reader === "local" ? " Later retries of this batch also read the boxes set to AI with AI." : ""}
						</p>
					) : (
						<p>{hasValues ? "Useful after an update of the offline reader. " : ""}Free, and nothing leaves this computer.</p>
					)}
					<p>Boxes added to the template after processing are not read: process the batch again for those.</p>
				</div>
			),
			confirmLabel: engine === "template" ? "Read with AI" : `Read${again}${engine === "local" ? " offline" : ""}`,
		});
		if (ok) void readHandwriting(hasValues, engine);
	};

	// Keyboard: J/K or arrows move between sheets; V marks verified; X ticks the
	// open sheet; Ctrl/Cmd+A in the table ticks every row; Esc clears the ticks.
	useEffect(() => {
		const onKey = (event: KeyboardEvent) => {
			const target = event.target instanceof Element ? event.target : null;
			const inTable = Boolean(target && tableRef.current?.contains(target));
			// Enter and the answer keys act while reviewing: on the page, the sheet list or the open sheet
			// (another button keeps its own Enter).
			const reviewing = !target || target === document.body || inTable || Boolean(sheetPaneRef.current?.contains(target));
			if ((event.ctrlKey || event.metaKey) && !event.altKey && !event.shiftKey && event.key.toLowerCase() === "a" && inTable) {
				event.preventDefault();
				selectAllOnPage();
				return;
			}
			if (target?.closest(TYPING_TARGET)) return;
			// An open menu takes the keys (its arrows move between the items, Esc closes it): no review
			// shortcut acts behind it, even before focus moves into the menu (inspection W4).
			if (document.querySelector("[role='menu']")) return;
			// Ctrl/Cmd/Alt combinations (Ctrl+V paste, Ctrl+J…) are not review shortcuts.
			if (event.ctrlKey || event.metaKey || event.altKey) return;
			if (event.key === "Enter" && detail && reviewing) {
				event.preventDefault();
				stepProblem(event.shiftKey);
				return;
			}
			if (event.key.length === 1 && reviewing && answerKey(event.key)) {
				event.preventDefault();
				return;
			}
			if (event.key === "Escape") {
				// An open menu takes Esc first.
				if (selectionCount > 0 && !document.querySelector(".menu")) {
					event.preventDefault();
					clearSelection();
				}
			} else if (event.key === "j" || event.key === "ArrowDown" || event.key === "PageDown") {
				event.preventDefault();
				go(1);
			} else if (event.key === "k" || event.key === "ArrowUp" || event.key === "PageUp") {
				event.preventDefault();
				go(-1);
			} else if (event.key === "v" && detail) {
				event.preventDefault();
				toggleVerified();
			} else if (event.key === "x" && detail && positionOf(detail.i) >= 0) {
				event.preventDefault();
				toggleRow(detail.i, false);
			}
		};
		window.addEventListener("keydown", onKey);
		return () => window.removeEventListener("keydown", onKey);
	}); // eslint-disable-line react-hooks/exhaustive-deps

	const tableColumns = useMemo(() => (summary ? pickTableColumns(summary) : []), [summary?.summary, summary?.questions]); // eslint-disable-line react-hooks/exhaustive-deps
	// Values set "Do not read this value" in the template (ADR-061): blank on every sheet, shown as not read.
	const notRead = useMemo(() => new Set(summary?.summary.notReadColumns ?? []), [summary?.summary]);
	const questionColumns = useMemo(() => new Set(summary?.questions.map((q) => q.column) ?? []), [summary?.questions]);
	// Invisible rows that hold each column's longest value and each kind of status, so columns keep their widths
	// whichever rows are drawn (values are in a fixed-width font, so the longest is the widest).
	const sizerRows = useMemo<SheetRow[]>(() => {
		if (!virtual) return [];
		// The whole batch's longest values and widest status cells, kept in the agent's index (C3): columns keep their
		// widths whichever pages are fetched.
		const widths = summary?.widths;
		if (widths && summary?.sizers) {
			const longest = Object.fromEntries(tableColumns.map((column) => [column, "0".repeat(widths[column] ?? 0)]));
			return summary.sizers.map((row, index) => ({ ...row, i: -1 - index, file: "", values: longest }));
		}
		const loaded = rows.filter((row): row is SheetRow => Boolean(row));
		const values = longestValues(loaded, tableColumns);
		const widest = new Map<string, { row: SheetRow; length: number }>();
		for (const row of loaded) {
			const reasons = !row.verified && row.status !== "ok" && row.issues.length > 0;
			const key = row.verified ? "verified" : reasons ? `reasons-${row.status}` : `badge-${row.status}`;
			const length = reasons ? issueSummary(groupIssues(row.issues, lead)).length : 0;
			const best = widest.get(key);
			if (!best || length > best.length) widest.set(key, { row, length });
		}
		return Array.from(widest.values(), ({ row }, index) => ({ ...row, i: -1 - index, file: "", values }));
	}, [virtual, rows, tableColumns, lead, summary?.widths, summary?.sizers]);

	if (loadError) {
		return (
			<div className="page">
				<div className="page-inner narrow">
					<Notice tone="error" title="These results could not be opened" action={<Button size="sm" onClick={() => navigate("results")}>Back to results</Button>}>
						{loadError}
					</Notice>
				</div>
			</div>
		);
	}
	if (!summary) {
		return (
			<div className="page">
				<div className="skeleton" style={{ height: 400 }} />
			</div>
		);
	}

	// A reading or corrections being added to a list already on screen: the rows stay (with a line saying so) and the
	// list is read again when that work ends; only a list prepared from the start replaces the table (WINDOW2 item 3).
	const folding = Boolean(preparing && rows.length && (preparing.kind === "handwriting" || preparing.kind === "edits"));
	const blocking = Boolean(preparing) && !folding;
	const counts = summary.statusCounts ?? { ok: 0, review: 0, error: 0 };
	const counted = Boolean(summary.statusCounts) && !blocking;
	const filterCount = (key: FilterKey): number | null => {
		if (key === "all") return summary.summary.counts.total;
		if (!counted) return null;
		if (key === "attention") return counts.review + counts.error;
		if (key === "error") return counts.error;
		if (key === "edited") return summary.reviewedCount;
		return summary.issueCounts?.[key] ?? 0;
	};
	// The active filter stays visible even when its count drops to zero.
	const visibleFilters = FILTERS.filter((item) => ["all", "attention", "error", "edited"].includes(item.key) || item.key === filter || (filterCount(item.key) ?? 0) > 0);

	const selecting = selectionCount > 0;
	const hw = summary.handwriting ?? null;
	const hwOffer = hw ? handwritingOffer(hw) : null;
	const hwRunning = hwJob?.state === "running" ? hwJob : null;
	const hwBusy = hwJob?.state === "running" || hwJob?.state === "queued";
	const hwUnsureBoxes = hw?.unsureBoxes ?? 0;
	const hwUnsureSheets = hw?.unsureSheets ?? 0;
	// Boxes only AI can read, while the batch is read offline (Offline or Off when processed): the AI line says so.
	const hwAiOnly = hw?.reader === "local" ? (hw.aiOnly ?? []).map((zone) => zone.name) : [];
	// "Read handwriting again offline" when a box can be read offline, and "Read the boxes set to AI with AI"
	// when a box is set to AI and AI is set up (an older agent: the batch's reader).
	const hwAgain: Array<"local" | "template" | undefined> = !hw
		? []
		: hw.reader === undefined
			? [undefined]
			: [...((hw.offline ?? 0) > 0 ? (["local"] as const) : []), ...(ai.configured && (hw.aiBoxes ?? hw.aiOnly ?? []).length > 0 ? (["template"] as const) : [])];
	// A Google batch waiting for AI's answers: the handwriting is not read meanwhile (both write the readings).
	const batchActive = aiBatchActive(aiBatch);
	// An agent that knows Google batches sends "aiBatch" with the summary; a batch can go when a box is set to AI or a value is unsure.
	const canBatch = summary.aiBatch !== undefined && Boolean(hw?.read) && !batchActive && ((hw?.aiBoxes ?? []).length > 0 || hwUnsureBoxes > 0);
	// ADR-071: what AI already read in this run. Results says so (when, how many sheets, the cost); a send that would ask AI
	// again is only in the menu, and asks first with the count and the cost (Cancel the default). Nothing here is a plain
	// button that pays again.
	const aiDone = summary.aiDone ?? null;
	const failedRead = aiBatch?.state === "done" ? aiBatch.failedRead ?? null : null;
	const errorSheets = summary.statusCounts?.error ?? summary.summary.counts.error ?? 0;

	return (
		<div className="page full">
			{/* While sheets are ticked, the top bar becomes the bulk-action bar: same
			    height (the table never shifts under the pointer), filters stay usable. */}
			<div className={`topbar ${selecting ? "bulk-mode" : ""}`}>
				{selecting ? (
					<BulkBar
						count={selectionCount}
						allMatching={false}
						canSelectAllMatching={false}
						total={total}
						filterLabel={filter === "all" && !query.trim() ? null : [filter === "all" ? null : FILTERS.find((item) => item.key === filter)?.label, query.trim() ? `“${query.trim()}”` : null].filter(Boolean).join(", ")}
						busy={bulkBusy}
						onSelectAllMatching={() => setSelection({ all: true, ids: new Set<number>() })}
						onClear={clearSelection}
						onVerify={() => void runBulk("verify")}
						onUnverify={() => void runBulk("unverify")}
						onSetValue={() => setSetValueOpen(true)}
						onRevert={() => void revertSelected()}
						onExport={() => void exportSelected()}
						onCopy={() => void copyFileNames()}
					/>
				) : (
					<>
						<div className="topbar-title">
							{back ? (
								<Button size="sm" className="back-to" icon={<CaretLeft size={14} />} onClick={() => (window.location.hash = back.href)} data-tip={`Back to ${back.label}`} data-tip-desc="Returns to the student in Evaluate.">
									<span className="truncate">Back to {back.label}</span>
								</Button>
							) : (
								<IconButton label="All results" onClick={() => navigate("results")}>
									<CaretLeft size={16} />
								</IconButton>
							)}
							<h1 className="topbar-name" title={summary.summary.label ? baseName(summary.summary.outputDir) : undefined}>
								<KeepEndName name={summary.summary.label || baseName(summary.summary.outputDir)} />
							</h1>
							<IconButton label="Name this batch" size="sm" onClick={() => setRenamingOpen(true)} data-tip-desc="Shown on the Results screen; the folder and the result files keep their names.">
								<PencilSimple size={14} />
							</IconButton>
							<span className="crumb">{summary.summary.templateName}</span>
							<GuideLink id="results-review-tour" title="The review screen" />
						</div>
						<div className="topbar-actions">
							{Boolean(summary.summary.intelligenceColumns?.length) && (
								<span
									className="intelligence-switch"
									data-tip="Intelligence"
									data-tip-desc="On: the answers by the team's marking rules (Decide), without their review flags. Off: the standard reading, where every mark dark enough to be an answer counts and two answers are flagged for review. The review, the counts, the grades and the result files follow this switch: switching writes the result files again. New batches start with it on."
								>
									<Switch checked={Boolean(summary.summary.intelligenceOn)} onChange={(on) => void switchIntelligence(on)} disabled={switchingIntelligence} label="Intelligence" />
								</span>
							)}
							<div className="review-counts">
								<span className="badge ok">{formatNumber(counts.ok)} OK</span>
								<span className="badge review">{formatNumber(counts.review)} to review</span>
								{counts.error > 0 && (
									<span
										className="badge error"
										data-tip="Error sheets: not read properly"
										data-tip-desc="The corner markers were not found, the alignment is unsure, the sheet is printed on another form, or the image could not be opened. AI cannot read these sheets either: correct them on this screen, scan them again, or process them with the right template."
									>
										{formatNumber(counts.error)} {counts.error === 1 ? "error" : "errors"}
									</span>
								)}
							</div>
							{hwRunning ? (
								<>
									<Button size="sm" icon={<Signature size={14} />} disabled>
										Reading {formatNumber(hwRunning.progress.done)}/{hwRunning.progress.total ? formatNumber(hwRunning.progress.total) : "…"}
									</Button>
									<Button
										size="sm"
										icon={<Stop size={14} weight="fill" />}
										onClick={() => void stopHandwriting()}
										disabled={!hwStopArmed || hwStopping}
										loading={hwStopping}
										data-tip="Stop reading"
										data-tip-desc="Stops the handwriting reading now. Values already in the results stay as they are, and sheets read so far are not read again when you continue."
									>
										{hwStopping ? "Stopping…" : "Stop reading"}
									</Button>
								</>
							) : hw && hwOffer === "read" && !batchActive ? (
								<Button
									size="sm"
									icon={<Signature size={14} />}
									onClick={() => void readHandwriting()}
									data-tip="Read handwriting"
									data-tip-desc={`Reads ${handwritingBoxes(hw)} of this batch's template now, with ${handwritingEngines(hw)}.${hw.engines.includes("gemini") ? " AI costs one request per sheet." : ""} Bubbles are not read again. Boxes added to the template after processing are not read: process the batch again for those.`}
								>
									Read handwriting
								</Button>
							) : hw && hwOffer === "continue" && !batchActive ? (
								<Button size="sm" icon={<Signature size={14} />} onClick={() => void readHandwriting()} data-tip="Continue reading handwriting" data-tip-desc={continueTip(hw)}>
									Continue reading handwriting{hw.missing + hw.failed > 0 && ` (${formatNumber(hw.missing + hw.failed)} left)`}
								</Button>
							) : hw && hwOffer === "retry" && !batchActive ? (
								<Button
									size="sm"
									icon={<Signature size={14} />}
									onClick={() => void readHandwriting()}
									data-tip="Retry handwriting"
									data-tip-desc={`Reads the handwriting again on the ${plural(hw.failed, "sheet")} where it failed, with ${handwritingEngines(hw)}. Sheets already read are kept.${hw.engines.includes("gemini") ? " AI costs one request per sheet." : ""}`}
								>
									Retry handwriting ({formatNumber(hw.failed)})
								</Button>
							) : null}
							<Button size="sm" icon={<ChartBar size={14} />} onClick={() => navigate("evaluate", { dir })}>
								Grade
							</Button>
							<Button size="sm" variant="primary" icon={<ArrowClockwise size={14} />} onClick={doExport} loading={exporting} data-tip={exportProgress || undefined}>
								{exporting && exportProgress ? shortProgress(exportProgress) : "Save result files"}
							</Button>
							<IconButton label="Column order" data-tip-desc="The order and titles of the columns in the result files, CRATOR's own (File, Error, File Path, ...) too: for this batch and the template." onClick={() => setOrderOpen(true)} disabled={exporting}>
								<Columns size={16} />
							</IconButton>
							{Boolean(summary.summary.intelligenceColumns?.length) && (
								<IconButton label="Save readings" data-tip-desc="Saves the whole batch with the intelligent answers, the standard reading or both, as Excel or CSV files of their own. The result files stay as they are." onClick={() => setReadingsOpen(true)}>
									<Files size={16} />
								</IconButton>
							)}
							<Menu
								trigger={(props) => (
									<IconButton label="Open files" {...props}>
										<FolderOpen size={16} />
									</IconButton>
								)}
							>
								{(close) => (
									<>
										<button type="button" onClick={() => (close(), void openRunPath(dir, "folder").catch((error) => toast("error", "Could not open the folder", errorMessage(error))))}>
											<FolderOpen size={15} /> Open results folder
										</button>
										{summary.files.xlsx && (
											<button type="button" onClick={() => (close(), void openRunPath(dir, "xlsx").catch((error) => toast("error", "Could not open the file", errorMessage(error))))}>
												<FileXls size={15} /> Open Excel
											</button>
										)}
										{summary.files.csv && (
											<button type="button" onClick={() => (close(), void openRunPath(dir, "csv").catch((error) => toast("error", "Could not open the file", errorMessage(error))))}>
												<FileCsv size={15} /> Open CSV
											</button>
										)}
										{summary.files.accdb && (
											<button type="button" onClick={() => (close(), void openRunPath(dir, "accdb").catch((error) => toast("error", "Could not open the file", errorMessage(error))))}>
												<Database size={15} /> Open Access database
											</button>
										)}
									</>
								)}
							</Menu>
							{((hw?.read && hwAgain.length > 0) || canBatch || (aiDone && hw && hwUnsureBoxes > 0)) && (
								<Menu
									trigger={(props) => (
										<IconButton label="More actions" {...props}>
											<DotsThree size={18} weight="bold" />
										</IconButton>
									)}
								>
									{(close) => (
										<>
											{canBatch && hw && (
												<button type="button" disabled={Boolean(hwRunning) || sendingBatch} onClick={() => (close(), offerAiBatch(hw))}>
													<CloudArrowUp size={15} /> {aiDone ? "Send the whole batch to Google again (paid)…" : "Send to AI in a Google batch (half price)…"}
												</button>
											)}
											{aiDone && hw && hwUnsureBoxes > 0 && hwUnsureSheets > 0 && (
												<button type="button" disabled={Boolean(hwRunning) || hwBusy || batchActive} onClick={() => (close(), offerAiUnsure(hw))}>
													<Signature size={15} /> Read the unsure sheets with AI again (paid)…
												</button>
											)}
											{hw?.read &&
												hwAgain.map((engine) => (
													<button key={engine ?? "again"} type="button" disabled={Boolean(hwRunning) || batchActive} onClick={() => (close(), void confirmReading(hw, engine))}>
														<Signature size={15} />{" "}
														{engine === "template"
															? aiDone
																? "Read the boxes set to AI with AI again (paid)…"
																: "Read the boxes set to AI with AI…"
															: engine === "local"
																? "Read handwriting again offline…"
																: "Read handwriting again…"}
													</button>
												))}
										</>
									)}
								</Menu>
							)}
						</div>
					</>
				)}
			</div>
			{hwJob?.state === "running" && <ProgressBar value={hwJob.progress.done} max={Math.max(1, hwJob.progress.total)} thin label="Handwriting progress" />}
			{aiBatch && !(aiDone && aiBatch.state === "done") && <AiBatchStrip dir={dir} batch={aiBatch} onChange={setAiBatch} onFinished={aiBatchFinished} onPartIn={refreshRows} />}
			{aiDone && (
				<Notice
					tone="success"
					title="AI's answers are in."
					action={
						failedRead && !batchActive && !hwBusy ? (
							<Button size="sm" icon={<Signature size={14} />} onClick={() => void readFailed(failedRead)} loading={sendingBatch} disabled={selecting}>
								{failedWords(failedRead).button}
							</Button>
						) : undefined
					}
				>
					<div className="col gap-1 ai-done">
						{doneLines(aiDone).map((line) => (
							<span key={line}>{line}</span>
						))}
						{aiBatch?.state === "done" && aiBatch.mode === "failed" && <span>{doneText(aiBatch)}</span>}
						{failedRead && aiBatch?.mode !== "failed" && <span>{failedWords(failedRead).line}</span>}
						{aiBatch?.state === "done" &&
							aiBatch.mode !== "failed" &&
							checksText(aiBatch).map((line) => (
								<span key={line} className="secondary-text">
									{line}
								</span>
							))}
						{errorSheets > 0 && <span>{errorsLine(errorSheets)}</span>}
					</div>
				</Notice>
			)}
			{!exporting && finishNotice(summary.finish) && (
				<Notice tone={summary.finish?.state === "running" || summary.finish?.state === "reading" ? "info" : "warning"}>{finishNotice(summary.finish)}</Notice>
			)}
			{!exporting && filesBehindNotice(summary.filesBehind) && <Notice tone="warning">{filesBehindNotice(summary.filesBehind)}</Notice>}
			{handwritingLostNotice(summary.finish) && <Notice tone="warning">{handwritingLostNotice(summary.finish)}</Notice>}
			{(summary.summary as { resultFiles?: string }).resultFiles === "shared" && <ScanMovesStatus dir={dir} offerMove />}
			{summary.sealPending && licence?.enforced && licence.type === "demo" && (
				<Notice tone="info">Waiting to confirm this batch with the CRATOR server — connect to the internet.</Notice>
			)}
			{summary.sealFailure && licence?.enforced && licence.type === "demo" && (
				<Notice tone="warning">
					This batch could not be confirmed. Contact CRATOR support, or use a full licence to evaluate it.
				</Notice>
			)}
			{hw && hwUnsureBoxes > 0 && hwUnsureSheets > 0 && !hwBusy && !selecting && !batchActive && aiDone && (
				<div className="hw-strip" role="note">
					<Info size={15} weight="fill" aria-hidden />
					<span className="grow">{stillUnsureLine(hwUnsureBoxes, hwUnsureSheets, partlyAnswered(aiDone))}</span>
				</div>
			)}
			{hw && hwUnsureBoxes > 0 && hwUnsureSheets > 0 && !hwBusy && !selecting && !batchActive && !aiDone && (
				<div className="hw-strip" role="note">
					<Info size={15} weight="fill" aria-hidden />
					<span className="grow">
						{formatNumber(hwUnsureBoxes)} handwriting {hwUnsureBoxes === 1 ? "box" : "boxes"} on {plural(hwUnsureSheets, "sheet")} {hwUnsureBoxes === 1 ? "is" : "are"} unsure, crossed out or not in {hwUnsureBoxes === 1 ? "its" : "their"} form.
					</span>
					{canBatch && (
						<Button
							size="sm"
							icon={<CloudArrowUp size={14} />}
							onClick={() => offerAiBatch(hw)}
							loading={sendingBatch}
							data-tip="Google batch, half price"
							data-tip-desc="Every sheet's boxes set to AI (and these unsure values) go to Google in one batch at half the price; the answers come within hours and the result files are written then."
						>
							Google batch
						</Button>
					)}
					<Button size="sm" icon={<Signature size={14} />} onClick={() => offerAiUnsure(hw)} data-tip="Read with AI now" data-tip-desc="Only the sheets with unsure values go to AI, at once and at the full price.">
						Read with AI
					</Button>
				</div>
			)}
			{hw && hwAiOnly.length > 0 && !hwRunning && !selecting && !batchActive && !aiDone && (
				<div className="hw-strip" role="note">
					<Info size={15} weight="fill" aria-hidden />
					<span className="grow">
						{hwAiOnly.length === 1 ? `${quoteNames(hwAiOnly)} holds` : `${formatNumber(hwAiOnly.length)} handwriting boxes (${quoteNames(hwAiOnly)}) hold`} several values, which only AI can read.
						{!ai.configured && (
							<>
								{" "}
								<button
									type="button"
									className="link-button"
									onClick={() => {
										afterAiKey.current = () => void confirmReading(hw, "template");
										setAiKeyOpen(true);
									}}
								>
									Add an AI key
								</button>{" "}
								to read {hwAiOnly.length === 1 ? "it" : "them"}.
							</>
						)}
					</span>
					{ai.configured && (
						<Button size="sm" icon={<Signature size={14} />} onClick={() => void confirmReading(hw, "template")} data-tip="Read the boxes set to AI with AI" data-tip-desc="Reads the boxes set to AI with AI, these included; the boxes set to Offline are read offline again. One request per sheet; you confirm first.">
							Read with AI
						</Button>
					)}
				</div>
			)}
			<RenameDialog
				dir={renamingOpen ? dir : null}
				current={summary.summary.label ?? ""}
				folder={baseName(summary.summary.outputDir)}
				onClose={() => setRenamingOpen(false)}
				onSaved={() => void reload()}
			/>
			{summary && (
				<ColumnOrderDialog
					open={orderOpen}
					onClose={() => setOrderOpen(false)}
					columns={summary.resultColumns ?? summary.summary.columns.map((name) => ({ name, title: name, fixed: null }))}
					templateName={summary.summary.templateName}
					saving={ordering}
					onSave={(rows, template) => void saveColumnOrder(rows, template)}
					loadTemplateOrder={summary.resultColumns ? () => runTemplateColumns(dir) : undefined}
				/>
			)}
			{summary && Boolean(summary.summary.intelligenceColumns?.length) && (
				<SaveReadingsDialog
					open={readingsOpen}
					onClose={() => setReadingsOpen(false)}
					batchName={baseName(summary.summary.outputDir)}
					saving={savingReadings}
					onSave={(readings, formats) => void saveReadings(readings, formats)}
				/>
			)}
			<AiKeyDialog
				open={aiKeyOpen}
				onClose={() => setAiKeyOpen(false)}
				onSaved={() => {
					const next = afterAiKey.current;
					afterAiKey.current = null;
					next?.();
				}}
				title="Add an AI key"
				description="Add a Google Gemini API key to read these handwriting boxes with AI."
			/>
			<div className="review-layout">
				<section className="review-table-pane">
					<div className="review-toolbar">
						<div className="search-box">
							<MagnifyingGlass size={15} />
							<input className="input sm" placeholder="Search file or ID" value={query} onChange={(event) => changeQuery(event.target.value)} />
							{query && (
								<IconButton label="Clear search" size="sm" onClick={() => changeQuery("")}>
									<X size={13} />
								</IconButton>
							)}
						</div>
						<div className="chip-row" role="group" aria-label="Filter sheets">
							{visibleFilters.map((item) => {
								const kind = item.issue ? ISSUE_KINDS[item.issue] : undefined;
								return (
									<button
										key={item.key}
										type="button"
										className="chip"
										aria-pressed={filter === item.key}
										onClick={() => changeFilter(item.key)}
										data-tip={kind ? (kind.sheets ?? kind.text) : item.tip}
										data-tip-desc={kind ? SEVERAL_FILTERS : item.tipDesc}
										data-tip-side="bottom"
									>
										{item.label}
										<span className="count">{filterCount(item.key) === null ? "…" : formatNumber(filterCount(item.key) ?? 0)}</span>
									</button>
								);
							})}
						</div>
						{selectionNote && !selecting && (
							<div className="selection-note" role="status">
								<Info size={13} weight="fill" /> {selectionNote}
							</div>
						)}
					</div>
					<div className="review-table" ref={tableRef} tabIndex={0} aria-label="Sheets" aria-rowcount={!blocking && total ? total + 1 : undefined} onScroll={virtual ? readView : undefined}>
						{summary.indexNote && <Notice tone="info">{summary.indexNote}</Notice>}
						{folding && preparing && (
							<div className="small muted list-folding" role="status" aria-live="polite" style={{ padding: "4px 12px" }}>
								{preparingText(preparing, formatNumber).replace(/…$/, "")}. The rows are shown as they were until it is done.
							</div>
						)}
						{blocking && preparing ? (
							<div className="col gap-3 list-preparing" style={{ padding: 24 }} role="status" aria-live="polite">
								<strong>{preparingText(preparing, formatNumber)}</strong>
								<ProgressBar value={preparing.done} max={Math.max(1, preparing.total)} indeterminate={!preparing.total} label="List progress" />
								<span className="small muted">
									{preparing.kind === "handwriting"
										? "The handwriting read meanwhile is added to the list. The list shows again in a moment."
										: "CRATOR prepares the list of a batch once on this computer; after that it opens at once. The buttons above work meanwhile."}
								</span>
							</div>
						) : rows.length ? (
							<table className={`table grid-table selectable${virtual ? " virtual" : ""}`}>
								<thead>
									<tr>
										<th
											className="sticky-col-0 select-cell"
											onClick={() => (allOnPageChecked ? clearSelection() : selectAllOnPage())}
											data-tip={allOnPageChecked ? "Clear the selection" : "Select every sheet in the list"}
											data-tip-key="Ctrl+A"
											data-tip-desc="Tick sheets to act on several at once, or Ctrl+click rows. Shift+click selects a range, X ticks the open sheet, Esc clears."
										>
											<SelectBox checked={allOnPageChecked} indeterminate={checkedOnPage > 0} label="Select every sheet in the list" />
										</th>
										<th className="sticky-col-1">Sheet</th>
										<th className="sticky-col-2">Status</th>
										{tableColumns.map((column) => (
											<th key={column} className={`${questionColumns.has(column) ? "q-col" : ""}${leftOutOfFiles(summary?.resultColumns, column) ? " left-out" : ""}${notRead.has(column) ? " not-read" : ""}`} title={notRead.has(column) ? `${column}: not read (“Do not read this value” in the template)` : leftOutOfFiles(summary?.resultColumns, column) ? `${column}: left out of the result files (Column order)` : column}>
												{column}
											</th>
										))}
									</tr>
								</thead>
								<tbody>
									{sizerRows.map((row) => (
										<SheetTableRow key={row.i} row={row} columns={tableColumns} current={false} checked={false} lead={lead} actions={rowActions} notRead={notRead} sizer />
									))}
									{shown.before > 0 && (
										<tr className="spacer" aria-hidden="true">
											<td colSpan={tableColumns.length + 3} style={{ height: shown.before }} />
										</tr>
									)}
									{Array.from({ length: Math.max(0, shown.last - shown.first) }, (_unused, k) => {
										const at = shown.first + k;
										const row = rows[at];
										const page = Math.floor(at / PAGE_ROWS);
										return row ? (
											<SheetTableRow key={row.i} row={row} position={at} columns={tableColumns} current={row.i === selectedIndex} checked={selection.ids.has(row.i)} lead={lead} actions={rowActions} notRead={notRead} />
										) : (
											<PlaceholderRow
												key={`placeholder-${at}`}
												position={at}
												span={tableColumns.length + 3}
												failed={failedPages.has(page)}
												first={at === shown.first || at % PAGE_ROWS === 0}
												onRetry={() => retryPage(page)}
											/>
										);
									})}
									{shown.after > 0 && (
										<tr className="spacer" aria-hidden="true">
											<td colSpan={tableColumns.length + 3} style={{ height: shown.after }} />
										</tr>
									)}
								</tbody>
							</table>
						) : loadingRows ? (
							<div className="col gap-2" style={{ padding: 16 }}>
								<div className="skeleton" style={{ height: 32 }} />
								<div className="skeleton" style={{ height: 32 }} />
							</div>
						) : (
							<EmptyState icon={<CheckCircle size={22} />} title={filter === "attention" ? "Nothing needs attention" : "No sheets match"}>
								{filter === "attention" ? "Every sheet read cleanly. Save the result files or grade the batch." : "Try another filter or search."}
							</EmptyState>
						)}
					</div>
				</section>
				<section className="review-sheet-pane" ref={sheetPaneRef}>
					{detail ? (
						<>
							<div className="sheet-head">
								<div className="row grow">
									<IconButton label="Previous sheet" data-tip-key="K" size="sm" onClick={() => go(-1)} disabled={!rows.length || position === 0 || (position < 0 && positionRef.current <= 0)}>
										<ArrowUp size={15} />
									</IconButton>
									<IconButton label="Next sheet" data-tip-key="J" size="sm" onClick={() => go(1)} disabled={!rows.length || position >= rows.length - 1}>
										<ArrowDown size={15} />
									</IconButton>
									<div className="col grow" style={{ gap: 0 }}>
										<strong className="truncate" title={detail.path}>
											{detail.file}
										</strong>
										<span className="xsmall muted">
											{position >= 0 ? `${formatNumber(position + 1)} of ${formatNumber(total)}` : `Not in this list (${formatNumber(total)} sheets)`} · {detail.folder}
										</span>
										{detail.turned && <span className="xsmall muted">Scanned upside down: read and shown upright</span>}
									</div>
								</div>
								<Button size="sm" variant={detail.verified ? "subtle" : "default"} icon={<CheckCircle size={14} weight={detail.verified ? "fill" : "regular"} />} onClick={toggleVerified} data-tip={detail.verified ? "Mark not verified" : "Mark verified"} data-tip-key="V">
									{detail.verified ? "Verified" : "Mark verified (V)"}
								</Button>
							</div>
							<div className="sheet-body">
								<SheetViewer
									imageUrl={sheetImageUrl(dir, detail.i, summary.viewExtent ? Math.round((1240 * summary.viewExtent[2]) / summary.pageDimensions[0]) : 1240, detail.aligned, imageVersion, Boolean(summary.viewExtent))}
										extent={summary.viewExtent ?? null}
									pageDimensions={summary.pageDimensions}
									overlay={summary.overlay}
									marked={detail.marked}
									issues={detail.issues}
									edited={detail.edited}
									aligned={detail.aligned}
									focus={focus}
									selectedColumn={selectedColumn}
									onSelectColumn={(column) => {
										setSelectedColumn(column);
										setFocus({ column, nonce: Date.now() });
									}}
									zoneValues={detail.values}
								/>
								<FieldEditor
									summary={summary}
									detail={detail}
									lead={lead}
									selectedColumn={selectedColumn}
									onSelectColumn={(column) => {
										setSelectedColumn(column);
										setFocus({ column, nonce: Date.now() });
									}}
									onSave={(i, values) => saveSheet(i, { values })}
									onCommitted={() => void queue.idle().then(refreshRows)}
									onInvalid={(column, message) => toast("error", `${column} was not saved`, message)}
									saveState={saveState}
									dirtyRef={editorDirty}
								/>
							</div>
						</>
					) : (
						<EmptyState icon={<ListChecks size={22} />} title="Select a sheet">
							Pick a row to see the scan with every detected mark.
						</EmptyState>
					)}
				</section>
			</div>
			<SetValueDialog
				open={setValueOpen}
				onClose={() => setSetValueOpen(false)}
				summary={summary}
				count={selectionCount}
				// The field the editor shows (FieldEditor falls back to the first column when none is selected).
				initialColumn={detail && !(selectedColumn && summary.summary.columns.includes(selectedColumn)) ? summary.summary.columns[0] ?? null : selectedColumn}
				onApply={(column, value) => runBulk("set", { [column]: value })}
			/>
		</div>
	);
}

/** One table row. Memoised: ticking or opening a sheet re-renders that row only, even with 400 rows of 60 columns. */
/** A row of the list not fetched yet (or whose page could not be fetched: "Try again" in its place). It cannot be
 * opened, ticked or edited; a move onto it waits for it. */
const PlaceholderRow = memo(function PlaceholderRow({ position, span, failed, first, onRetry }: { position: number; span: number; failed: boolean; first: boolean; onRetry: () => void }) {
	return (
		<tr className="placeholder" aria-rowindex={position + 2} aria-busy={!failed || undefined}>
			<td colSpan={span}>
				{failed && first ? (
					<span className="small muted">
						These sheets could not be loaded.{" "}
						<button type="button" className="link" onClick={onRetry}>
							Try again
						</button>
					</span>
				) : (
					<span className="placeholder-line" aria-hidden="true" />
				)}
			</td>
		</tr>
	);
});

const SheetTableRow = memo(function SheetTableRow({
	row,
	position,
	columns,
	current,
	checked,
	lead,
	actions,
	notRead,
	sizer = false,
}: {
	row: SheetRow;
	/** Its place in the list (aria-rowindex). */
	position?: number;
	columns: string[];
	current: boolean;
	checked: boolean;
	/** The filtered issue kind: named first in the status. */
	lead: string | null;
	actions: RowActions;
	/** Values set "Do not read this value": a blank one says not read (ADR-061). */
	notRead?: ReadonlySet<string>;
	/** An invisible row that only sizes the columns of a list drawn in part (see sizerRows). */
	sizer?: boolean;
}) {
	const issueCols = new Set(row.issues.map((item) => item.col));
	const editedCols = new Set(row.edited);
	// Ctrl/Cmd+click on a row ticks it, Shift+click ticks a range, as with the boxes.
	const ticking = (event: React.MouseEvent) => event.ctrlKey || event.metaKey || event.shiftKey;
	return (
		<tr
			data-sheet={sizer ? undefined : row.i}
			aria-hidden={sizer || undefined}
			aria-rowindex={sizer || position === undefined ? undefined : position + 2}
			className={sizer ? "sizer" : `${current ? "selected" : ""}${checked ? " checked" : ""}`}
			// Shift+click must not select the text between two clicks.
			onMouseDown={(event) => event.shiftKey && event.preventDefault()}
			onClick={(event) => (ticking(event) ? actions.check(row.i, event.shiftKey) : actions.open(row.i))}
		>
			<td
				className="sticky-col-0 select-cell"
				// Shift+click must not select the text between two clicks.
				onMouseDown={(event) => event.shiftKey && event.preventDefault()}
				onClick={(event) => {
					event.stopPropagation();
					actions.check(row.i, event.shiftKey);
				}}
			>
				<SelectBox checked={checked} label={`Select ${row.file}`} />
			</td>
			<td className="sticky-col-1">
				<span className="truncate file-cell" title={row.rel}>
					{row.file}
				</span>
			</td>
			<td className="sticky-col-2">
				{row.verified ? (
					<span className="badge info">
						<CheckCircle size={12} weight="fill" /> Verified
					</span>
				) : row.status !== "ok" && row.issues.length ? (
					<StatusReasons status={row.status} issues={row.issues} lead={lead} />
				) : (
					<StatusBadge status={row.status} />
				)}
			</td>
			{columns.map((column) => (
				<td
					key={column}
					className={`cell ${issueCols.has(column) ? "cell-issue" : ""} ${editedCols.has(column) ? "cell-edited" : ""}`}
					onClick={(event) => {
						event.stopPropagation();
						if (ticking(event)) actions.check(row.i, event.shiftKey);
						else actions.openCell(row.i, column);
					}}
				>
					{row.values[column] || (notRead?.has(column) ? <span className="muted not-read-cell">not read</span> : <span className="blank-dot">·</span>)}
				</td>
			))}
		</tr>
	);
});

function baseName(path: string): string {
	const parts = path.split(/[\\/]+/).filter(Boolean);
	return parts[parts.length - 1] ?? path;
}

function pickTableColumns(summary: RunSummary): string[] {
	const columns = summary.summary.columns;
	// An order saved on this screen is shown as the files list it; otherwise details first, then questions.
	if (summary.summary.columnsOrdered) return columns;
	const questionSet = new Set(summary.questions.map((q) => q.column));
	const leading = columns.filter((column) => !questionSet.has(column));
	const questions = columns.filter((column) => questionSet.has(column));
	return [...leading, ...questions];
}

// ------------------------------------------------------------- field editor

function SaveIndicator({ state }: { state: SaveState }) {
	return (
		<span className={`save-state ${state}`} role="status" aria-live="polite">
			{state === "saving" && (
				<>
					<Spinner size={10} /> Saving…
				</>
			)}
			{state === "saved" && (
				<>
					<Check size={12} weight="bold" /> Saved
				</>
			)}
			{state === "error" && (
				<>
					<WarningCircle size={13} weight="fill" /> Not saved
				</>
			)}
		</span>
	);
}

/**
 * Why the open sheet needs review: every issue by kind, each field a button
 * that shows it on the scan and in the editor. Verified and clean sheets say
 * so; a sheet that was not read is explained by the notice above.
 */
function SheetReasons({ detail, column, lead, onSelectColumn }: { detail: SheetDetail; column: string; lead: string | null; onSelectColumn: (column: string) => void }) {
	const fieldIssues = detail.issues.filter((item) => item.col);
	if (detail.verified) {
		return (
			<p className="sheet-state verified" role="status">
				<CheckCircle size={15} weight="fill" />
				<span>
					<strong>Verified.</strong> A reviewer checked this sheet, so its flags are cleared.
				</span>
			</p>
		);
	}
	if (!fieldIssues.length) {
		if (detail.status !== "ok") return null;
		return (
			<p className="sheet-state ok" role="status">
				<CheckCircle size={15} weight="fill" />
				<span>{detail.edited.length ? "Corrected: nothing left to check." : "Read cleanly: nothing to check."}</span>
			</p>
		);
	}
	return (
		<section className="reasons" aria-label="Why this sheet needs review">
			<h3 className="reasons-title">Needs review because</h3>
			<ul className="reasons-list">
				{groupIssues(fieldIssues, lead).map((group) => (
					<li key={group.code} className={`reason ${group.code === "low_conf" || group.code === "light_mark" || group.code === "centre_mark" || group.code === "frame_check" || group.code === "icr_low" || group.code === "hw_crossed" ? "unclear" : ""}`}>
						<span className="reason-text">{group.kind.text}</span>
						<span className="reason-fields">
							{group.items.map((item, index) => {
								const extra = issueDetail(item);
								return (
									<button
										key={`${item.col}\u0000${index}`}
										type="button"
										className={`reason-field ${item.col === column ? "on" : ""}`}
										aria-pressed={item.col === column}
										onClick={() => onSelectColumn(item.col)}
										data-tip={`Show ${item.col}`}
										data-tip-desc={extra ? `${group.kind.text}: ${extra}.` : "Zooms to it on the scan and opens it here to check or correct."}
									>
										{item.col}
									</button>
								);
							})}
						</span>
					</li>
				))}
			</ul>
		</section>
	);
}

type TypedValue = { i: number; column: string; raw: string; options: ColumnOptions | null; saved: string; upper?: boolean };

/**
 * Edits apply at once: a bubble click saves immediately; a typed value saves
 * on Enter, when the field loses focus, when another field or sheet is
 * opened, or by itself 0.5 s after typing stops. Esc puts back the saved value.
 */
function FieldEditor({
	summary,
	detail,
	lead,
	selectedColumn,
	onSelectColumn,
	onSave,
	onCommitted,
	onInvalid,
	saveState,
	dirtyRef,
}: {
	summary: RunSummary;
	detail: SheetDetail;
	/** The filtered issue kind: listed first. */
	lead: string | null;
	selectedColumn: string | null;
	onSelectColumn: (column: string) => void;
	onSave: (i: number, values: Record<string, string>) => void;
	/** Enter after a change: the list is refreshed once the save has landed. */
	onCommitted: () => void;
	/** A typed value for a field that was left could not be saved. */
	onInvalid: (column: string, message: string) => void;
	saveState: SaveState;
	dirtyRef: MutableRefObject<boolean>;
}) {
	const columns = summary.summary.columns;
	const column = selectedColumn && columns.includes(selectedColumn) ? selectedColumn : columns[0];
	const options = useMemo(() => columnOptions(summary.overlay, column), [summary.overlay, column]);
	const upper = useMemo(() => lettersOnly(summary.overlay, column), [summary.overlay, column]);
	const issues = detail.issues.filter((item) => item.col === column);
	const sheetIssues = detail.issues.filter((item) => !item.col);
	const value = detail.values[column] ?? "";
	const columnIndex = columns.indexOf(column);
	const fieldKey = `${detail.i}\u0000${column}`;
	// CRATOR's own columns as the result files will write them for this sheet (owner, 12 November 2026).
	const fileCells = useMemo(() => fileColumns(summary.summary, summary.resultColumns, detail), [summary.summary, summary.resultColumns, detail]);

	const [draft, setDraft] = useState(value);
	const [inputError, setInputError] = useState<string | null>(null);
	/** Typed and not saved yet. */
	const typed = useRef<TypedValue | null>(null);
	const timer = useRef<number | undefined>(undefined);
	const changedSinceEnter = useRef(false);
	const live = useRef({ fieldKey, value, onSave, onInvalid });
	live.current = { fieldKey, value, onSave, onInvalid };

	/** Save what was typed; false when it is not a valid value for its field. */
	const flush = useCallback((): boolean => {
		window.clearTimeout(timer.current);
		const job = typed.current;
		typed.current = null;
		dirtyRef.current = false;
		if (!job) return true;
		const stillHere = live.current.fieldKey === `${job.i}\u0000${job.column}`;
		const next = normalizeEntry(job.raw, job.options, job.upper);
		if (next === null) {
			const hint = job.options ? optionHint(job.options) : "This value cannot be used.";
			if (stillHere) {
				setInputError(hint);
				typed.current = job; // still not saved: leaving the field later says so (FINDINGS F35)
			} else live.current.onInvalid(job.column, `“${job.raw.trim()}” is not a valid answer. ${hint}`);
			return false;
		}
		if (stillHere) setDraft(next);
		// Compare with what is saved now: an earlier save may have landed meanwhile.
		if (next !== (stillHere ? live.current.value : job.saved)) {
			live.current.onSave(job.i, { [job.column]: next });
			changedSinceEnter.current = true;
		}
		return true;
	}, [dirtyRef]);

	// Another field or sheet: what was typed belongs to the one being left.
	useEffect(() => {
		setDraft(live.current.value);
		setInputError(null);
		return () => {
			flush();
		};
	}, [fieldKey, flush]);

	// The saved value changed (a save landed, a bulk action, verify…): follow it unless the reviewer is typing.
	useEffect(() => {
		if (typed.current) return;
		setDraft(value);
		setInputError(null);
	}, [value]);

	const type = (raw: string) => {
		setDraft(raw);
		setInputError(null);
		window.clearTimeout(timer.current);
		typed.current = { i: detail.i, column, raw, options, saved: value, upper };
		dirtyRef.current = true;
		timer.current = window.setTimeout(flush, AUTOSAVE_MS);
	};

	const pick = (next: string) => {
		window.clearTimeout(timer.current);
		typed.current = null;
		dirtyRef.current = false;
		setInputError(null);
		setDraft(next);
		if (next !== value) {
			onSave(detail.i, { [column]: next });
			changedSinceEnter.current = true;
		}
	};

	const move = (delta: number) => {
		const next = columns[Math.min(columns.length - 1, Math.max(0, columnIndex + delta))];
		if (next) onSelectColumn(next);
	};

	const chosen = options ? parseMarked(value, options.values) : new Set<string>();

	return (
		<div className="field-editor">
			{sheetIssues.map((item, index) => (
				<Notice key={index} tone={detail.status === "error" ? "error" : "warning"}>
					{issueLine(item)}.{detail.status === "error" && (item.code === "frame_check"
						? " Its answers are left blank in the result files until you check them and mark the sheet verified."
						: " You can still type the values by hand and mark the sheet verified.")}
				</Notice>
			))}
			<SheetReasons detail={detail} column={column} lead={lead} onSelectColumn={onSelectColumn} />
			<div className="row between">
				<div className="row">
					<IconButton label="Previous field" size="sm" onClick={() => move(-1)} disabled={columnIndex <= 0}>
						<CaretLeft size={14} />
					</IconButton>
					<strong className="editor-column">{column}</strong>
					<IconButton label="Next field" size="sm" onClick={() => move(1)} disabled={columnIndex >= columns.length - 1}>
						<CaretRight size={14} />
					</IconButton>
				</div>
				<div className="row editor-status">
					<SaveIndicator state={saveState} />
					{detail.edited.includes(column) && <span className="badge info">Edited</span>}
				</div>
			</div>
			{issues.map((item, index) => (
				<p key={index} className="small editor-issue">
					{issueLine(item)}
				</p>
			))}
			{detail.aiRead?.[column] !== undefined && (
				<p className="xsmall muted editor-ai-read" data-tip="As read by the AI" data-tip-desc="The value is AI's reading, tidied (spaces, dots or dashes at its ends, a misspelt gmail.com) or with a doubtful letter taken from another value. This is what AI gave.">
					As read by the AI: <span className="mono">{detail.aiRead[column] || "blank"}</span>
				</p>
			)}
			{options ? (
				<div className="option-bubbles" role="group" aria-label={`Answer for ${column}`}>
					{options.values.map((option) => {
						const isOn = chosen.has(option);
						return (
							<button
								key={option}
								type="button"
								className={`option-bubble ${isOn ? "on" : ""}`}
								aria-pressed={isOn}
								// Keep focus (and any typed text) where it is: the click itself saves.
								onMouseDown={(event) => event.preventDefault()}
								onClick={() => pick(toggleOption(option, options, chosen))}
							>
								{option}
							</button>
						);
					})}
					<button type="button" className="option-clear" onMouseDown={(event) => event.preventDefault()} onClick={() => pick("")} disabled={!value}>
						Clear
					</button>
				</div>
			) : null}
			<input
				className="input mono"
				value={draft}
				onChange={(event) => type(event.target.value)}
				onBlur={() => flush()}
				onKeyDown={(event) => {
					if (event.key === "Enter") {
						event.preventDefault();
						// An invalid value left from before is checked again.
						if (!typed.current && draft !== value) typed.current = { i: detail.i, column, raw: draft, options, saved: value, upper };
						if (!flush()) return;
						if (changedSinceEnter.current) {
							changedSinceEnter.current = false;
							onCommitted();
						}
						move(1);
					} else if (event.key === "Escape") {
						window.clearTimeout(timer.current);
						typed.current = null;
						dirtyRef.current = false;
						setDraft(value);
						setInputError(null);
					}
				}}
				aria-label={`Value for ${column}`}
				aria-invalid={inputError ? true : undefined}
				placeholder="blank"
				autoComplete="off"
				spellCheck={false}
			/>
			{inputError && <p className="field-error small">{inputError}</p>}
			<p className="xsmall muted">
				Click a bubble or type a value: changes save by themselves. In the box, <kbd>Enter</kbd> moves to the next field and <kbd>Esc</kbd> undoes typing. Elsewhere, an answer&apos;s key (<kbd>A</kbd>, <kbd>1</kbd>…) picks it and moves to the next problem, and <kbd>Enter</kbd> moves to the next problem, then the next sheet. <kbd>J</kbd>/<kbd>K</kbd> change sheet, <kbd>V</kbd> marks it verified.
			</p>
			{fileCells.length > 0 && (
				<div className="file-columns" role="group" aria-label="In the result files">
					<span className="xsmall muted file-columns-head" data-tip="In the result files" data-tip-desc={FILE_COLUMNS_HELP}>
						In the result files
					</span>
					{fileCells.map((cell) => (
						<div key={cell.key} className={`file-column ${cell.key === "correction" && cell.value === "1" ? "flag" : ""} ${cell.hidden ? "left-out" : ""}`} data-key={cell.key} title={cell.hidden ? "Left out of the result files (Column order)" : undefined}>
							<span className="file-column-title">{cell.title}</span>
							<span className={`file-column-value ${cell.value ? "" : "blank"}`}>{cell.value || "blank"}</span>
						</div>
					))}
				</div>
			)}
			<div className="editor-columns">
				{columns.map((name) => {
					const hasIssue = detail.issues.some((item) => item.col === name);
					return (
						<button key={name} type="button" className={`editor-chip ${name === column ? "on" : ""} ${hasIssue ? "issue" : ""} ${detail.edited.includes(name) ? "edited" : ""}`} onClick={() => onSelectColumn(name)} title={`${name}: ${detail.values[name] || "blank"}`}>
							<span className="editor-chip-name">{name}</span>
							<span className="editor-chip-value mono">{detail.values[name] || "·"}</span>
						</button>
					);
				})}
			</div>
		</div>
	);
}
