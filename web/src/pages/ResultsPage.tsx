import { memo, MutableRefObject, useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
	ArrowClockwise,
	ArrowDown,
	ArrowUp,
	CaretLeft,
	CaretRight,
	ChartBar,
	Check,
	CheckCircle,
	Database,
	FileCsv,
	FileXls,
	FolderOpen,
	FolderSimplePlus,
	Info,
	ListChecks,
	MagnifyingGlass,
	Signature,
	Trash,
	WarningCircle,
	X,
} from "@phosphor-icons/react";
import { errorMessage } from "../api/http";
import {
	bulkEditSheets,
	editSheet,
	exportRun,
	exportSelectedSheets,
	forgetRun,
	listRuns,
	openRun,
	openRunPath,
	runSheet,
	runSheetFiles,
	runSheets,
	runSummary,
	sheetImageUrl,
	startRunHandwriting,
	undoBulkEdit,
	waitForJob,
	type BulkAction,
	type BulkResult,
	type Job,
	type RunCounts,
	type RunEntry,
	type RunSummary,
	type SheetDetail,
	type SheetEditResult,
	type SheetFilter,
	type SheetRow,
	type SheetSelection,
} from "../api/platform";
import { BulkBar, copyText, plural, SelectBox, SetValueDialog, type BulkBusy } from "../components/ResultsBulk";
import { SheetViewer, parseMarked, type ViewerFocus } from "../components/SheetViewer";
import { columnOptions, lettersOnly, normalizeEntry, optionHint, toggleOption, type ColumnOptions } from "../lib/fieldOptions";
import { navigate, type Route } from "../lib/router";
import { SheetSaveQueue, withPatch, type SheetPatch } from "../lib/saveQueue";
import { formatDate, formatNumber, middleTruncate, useApp } from "../lib/store";
import { Button, EmptyState, IconButton, Menu, Notice, Panel, ProgressBar, Spinner, StatusBadge, useConfirm } from "../ui";

type FilterKey = "all" | "attention" | "review" | "error" | "multi" | "low_conf" | "icr_low" | "unread" | "duplicate" | "incomplete" | "blank" | "edited";

const FILTERS: Array<{ key: FilterKey; label: string; status?: string; issue?: string }> = [
	{ key: "all", label: "All" },
	{ key: "attention", label: "Needs attention", status: "review,error" },
	{ key: "error", label: "Errors", status: "error" },
	{ key: "multi", label: "Multiple marks", issue: "multi" },
	{ key: "low_conf", label: "Unclear marks", issue: "low_conf" },
	{ key: "icr_low", label: "Unclear handwriting", issue: "icr_low" },
	{ key: "incomplete", label: "Incomplete IDs", issue: "incomplete" },
	{ key: "unread", label: "Codes not read", issue: "unread" },
	{ key: "duplicate", label: "Duplicate IDs", issue: "duplicate" },
	{ key: "blank", label: "Required blanks", issue: "blank" },
	{ key: "edited", label: "Edited", issue: "edited" },
];

const PAGE_SIZE = 400;
/** A typed value saves itself this long after the last key press. */
const AUTOSAVE_MS = 500;
/** "Saving…" only shows when a save takes longer than this (no flicker on fast saves). */
const SAVING_DELAY_MS = 150;

/** Keys typed here are text, not review shortcuts (row checkboxes are not text fields). */
const TYPING_TARGET = "input:not([type='checkbox']):not([type='radio']), textarea, select, [contenteditable], [role='dialog']";

export function ResultsPage({ route }: { route: Route }) {
	const dir = route.query.get("dir");
	if (!dir) return <RunPickerView />;
	return (
		<ReviewView
			key={`${dir}|${route.query.get("q") ?? ""}|${route.query.get("col") ?? ""}`}
			dir={dir}
			initialFilter={FILTERS.some((item) => item.key === route.query.get("filter")) ? (route.query.get("filter") as FilterKey) : "all"}
			initialQuery={route.query.get("q") ?? ""}
			initialColumn={route.query.get("col")}
		/>
	);
}

// ----------------------------------------------------------------- run list

function RunPickerView() {
	const { toast, syncReviewCount } = useApp();
	const confirm = useConfirm();
	const [runs, setRuns] = useState<RunEntry[] | null>(null);
	const [opening, setOpening] = useState(false);
	const load = useCallback(() => {
		listRuns()
			.then((response) => {
				setRuns(response.runs);
				// The sidebar badge follows the same list (deleted or removed results drop out).
				syncReviewCount(response.runs);
			})
			.catch((error) => {
				setRuns([]);
				toast("error", "Results could not be listed", errorMessage(error));
			});
	}, [toast, syncReviewCount]);
	useEffect(load, [load]);

	const open = async () => {
		setOpening(true);
		try {
			const response = await openRun({ pick: true });
			navigate("results", { dir: response.dir });
		} catch (error) {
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
						<h1>Results</h1>
						<p className="lede">Review flagged sheets, correct values with the scan side by side, and export clean CSV and Excel files.</p>
					</div>
					<Button icon={<FolderSimplePlus size={15} />} onClick={open} loading={opening}>
						Open results folder
					</Button>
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
								<col style={{ width: "22%" }} />
								<col style={{ width: 84 }} />
								<col style={{ width: 92 }} />
								<col style={{ width: 150 }} />
								<col style={{ width: 52 }} />
							</colgroup>
							<thead>
								<tr>
									<th>Results</th>
									<th>Template</th>
									<th className="num">Sheets</th>
									<th className="num">Flagged</th>
									<th>Processed</th>
									<th />
								</tr>
							</thead>
							<tbody>
								{runs.map((run) => {
									const flagged = (run.counts?.review ?? 0) + (run.counts?.error ?? 0);
									return (
										<tr
										key={run.dir}
										className="clickable-row"
										tabIndex={0}
										aria-label={`Open results ${run.name}`}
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
													<strong className="truncate">{run.name}</strong>
													<span className="xsmall muted truncate" title={run.dir}>
														{middleTruncate(run.dir, 72)}
													</span>
												</div>
											</td>
											<td className="truncate" title={run.template}>{run.template}</td>
											<td className="num">{formatNumber(run.counts?.total)}</td>
											<td className="num">{flagged ? <span className="badge review">{formatNumber(flagged)}</span> : <span className="badge ok">0</span>}</td>
											<td className="small muted">{formatDate(run.created)}</td>
											<td onClick={(event) => event.stopPropagation()}>
												<Menu
													trigger={(props) => (
														<IconButton label={`More actions for ${run.name}`} size="sm" {...props}>
															<span aria-hidden>⋯</span>
														</IconButton>
													)}
												>
													{(close) => (
														<>
															<button type="button" onClick={() => (close(), navigate("evaluate", { dir: run.dir }))}>
																<ChartBar size={15} /> Grade
															</button>
															<button type="button" onClick={() => (close(), openRunPath(run.dir, "folder"))}>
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
																		await forgetRun(run.dir);
																		load();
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
	const { i, file, rel, folder, status, issues, edited, verified, values } = sheet;
	return { i, file, rel, folder, status, issues, edited, verified, values };
}

function replaceRow(rows: SheetRow[], row: SheetRow): SheetRow[] {
	return rows.some((item) => item.i === row.i) ? rows.map((item) => (item.i === row.i ? row : item)) : rows;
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

function ReviewView({ dir, initialFilter, initialQuery = "", initialColumn = null }: { dir: string; initialFilter: FilterKey; initialQuery?: string; initialColumn?: string | null }) {
	const { toast, refreshReviewCount, prefs } = useApp();
	const confirm = useConfirm();
	const [summary, setSummary] = useState<RunSummary | null>(null);
	const [loadError, setLoadError] = useState<string | null>(null);
	const [filter, setFilter] = useState<FilterKey>(initialFilter);
	const [query, setQuery] = useState(initialQuery);
	const [rows, setRows] = useState<SheetRow[]>([]);
	const [total, setTotal] = useState(0);
	const [loadingRows, setLoadingRows] = useState(false);
	const [selectedIndex, setSelectedIndex] = useState<number | null>(null);
	const [detail, setDetail] = useState<SheetDetail | null>(null);
	const [selectedColumn, setSelectedColumn] = useState<string | null>(null);
	const [focus, setFocus] = useState<ViewerFocus>(null);
	const [imageVersion, setImageVersion] = useState(0);
	const [exporting, setExporting] = useState(false);
	const [hwJob, setHwJob] = useState<Job | null>(null);
	const [selection, setSelection] = useState<Selection>(NO_SELECTION);
	const [selectionNote, setSelectionNote] = useState<string | null>(null);
	const [bulkBusy, setBulkBusy] = useState<BulkBusy>(null);
	const [setValueOpen, setSetValueOpen] = useState(false);
	const [saveState, setSaveState] = useState<SaveState>("idle");
	const tableRef = useRef<HTMLDivElement>(null);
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
	const editorDirty = useRef(false);
	const timers = useRef<{ saving?: number; saved?: number; note?: number }>({});
	const saveFailed = useRef(false);
	const summaryReady = summary !== null;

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
			send: (i, patch) => editSheet(dirRef.current, i, patch.values, patch.verified),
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

	const showSheet = useCallback((sheet: SheetRow) => {
		const row = rowOf(sheet);
		setRows((current) => replaceRow(current, row));
		setDetail((current) => (current && current.i === row.i ? { ...current, ...row } : current));
	}, []);

	queueHandlers.current = {
		onSaved: (i, result) => {
			savedLog.current.set(i, { epoch: ++savedEpoch.current, row: rowOf(result.sheet) });
			const pending = queue.pending(i);
			showSheet(pending ? withPatch(result.sheet, pending) : result.sheet);
			setSummary((current) => (current ? withCounts(current, result) : current));
		},
		onFailed: (i, error) => {
			saveFailed.current = true;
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
			setRows((current) => current.map((row) => (row.i === i ? withPatch(row, patch) : row)));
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
		};
	}, []);

	// ------------------------------------------------------------- loading

	const reload = useCallback(async () => {
		try {
			const next = await runSummary(dir);
			setSummary(next);
			setLoadError(null);
			refreshReviewCount();
		} catch (error) {
			setLoadError(errorMessage(error));
		}
	}, [dir, refreshReviewCount]);

	useEffect(() => {
		void reload();
	}, [reload]);

	const loadRows = useCallback(async () => {
		if (!summaryReady) return;
		const seq = ++rowsSeq.current;
		const since = savedEpoch.current;
		setLoadingRows(true);
		const spec = FILTERS.find((item) => item.key === filter)!;
		try {
			const response = await runSheets(dir, { status: spec.status, issue: spec.issue, q: query, limit: PAGE_SIZE });
			if (seq !== rowsSeq.current) return; // a newer list request was made meanwhile
			const fresh = response.sheets.map((row) => freshen(row, since));
			setRows(fresh);
			setTotal(response.total);
			setSelection((current) => pruneSelection(current, fresh, response.total));
			const open = selectedRef.current;
			const openRow = open === null ? undefined : fresh.find((row) => row.i === open);
			// Keep the open sheet's panel in step with the table.
			if (openRow) setDetail((current) => (current && current.i === openRow.i ? { ...current, ...openRow } : current));
			if (fresh.length && !openRow) {
				// The fixed sheet left the filtered list: continue with the sheet that
				// now sits at its position (the next one), not the first row.
				const at = Math.min(fresh.length - 1, Math.max(0, positionRef.current));
				setSelectedIndex(fresh[at].i);
			}
			if (!fresh.length) setSelectedIndex(null);
		} catch (error) {
			if (seq === rowsSeq.current) toast("error", "Sheets could not be loaded", errorMessage(error));
		} finally {
			if (seq === rowsSeq.current) setLoadingRows(false);
		}
	}, [dir, filter, query, summaryReady, toast, freshen]);

	const loadRowsRef = useRef(loadRows);
	loadRowsRef.current = loadRows;
	/** Ask the agent for the list again (sheets that no longer match the filter leave it). */
	const refreshRows = useCallback(() => void loadRowsRef.current(), []);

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
			.then((sheet) => {
				if (cancelled) return;
				setDetail(freshen(sheet, since));
				const requested = pendingColumn.current;
				pendingColumn.current = null;
				const firstIssue = sheet.issues.find((item) => item.col);
				if (requested) {
					setSelectedColumn(requested);
					setFocus({ column: requested, nonce: Date.now() });
				} else if (firstIssue) {
					setSelectedColumn(firstIssue.col);
					setFocus({ column: firstIssue.col, nonce: Date.now() });
				} else {
					setSelectedColumn(null);
					setFocus(null);
				}
			})
			.catch((error) => toast("error", "Sheet could not be loaded", errorMessage(error)));
		return () => {
			cancelled = true;
		};
	}, [dir, selectedIndex, toast, freshen]);

	const position = rows.findIndex((row) => row.i === selectedIndex);
	if (position >= 0) positionRef.current = position;

	const go = useCallback(
		(delta: number) => {
			if (!rows.length) return;
			const next = Math.min(rows.length - 1, Math.max(0, (position < 0 ? 0 : position) + delta));
			setSelectedIndex(rows[next].i);
			const node = tableRef.current?.querySelector<HTMLElement>(`[data-sheet="${rows[next].i}"]`);
			node?.scrollIntoView({ block: "nearest" });
		},
		[rows, position],
	);

	/** V and the Verified button: the sheet may then leave a filtered list, so the list is asked for again. */
	const toggleVerified = () => {
		if (!detail) return;
		saveSheet(detail.i, { values: {}, verified: !detail.verified });
		void queue.idle().then(refreshRows);
	};

	// ----------------------------------------------------------- selection

	const selectionCount = selection.all ? total : selection.ids.size;
	const checkedOnPage = selection.all ? rows.length : selection.ids.size;
	const allOnPageChecked = rows.length > 0 && checkedOnPage >= rows.length;

	const clearSelection = useCallback(() => {
		setSelection(NO_SELECTION);
		anchorRef.current = null;
	}, []);

	const selectAllOnPage = useCallback(() => {
		const current = rowsRef.current;
		if (current.length) setSelection({ all: false, ids: new Set(current.map((row) => row.i)) });
	}, []);

	/** Click toggles one sheet; Shift+click sets every sheet between the last click and this one. */
	const toggleRow = useCallback((i: number, range: boolean) => {
		const current = selectionRef.current;
		const list = rowsRef.current;
		const ids = new Set(current.all ? list.map((row) => row.i) : current.ids);
		const turnOn = !(current.all || current.ids.has(i));
		const anchor = anchorRef.current;
		const from = range && anchor !== null ? list.findIndex((row) => row.i === anchor) : -1;
		const to = from >= 0 ? list.findIndex((row) => row.i === i) : -1;
		if (from >= 0 && to >= 0) {
			for (let index = Math.min(from, to); index <= Math.max(from, to); index++) {
				if (turnOn) ids.add(list[index].i);
				else ids.delete(list[index].i);
			}
		} else if (turnOn) ids.add(i);
		else ids.delete(i);
		anchorRef.current = i;
		setSelection({ all: false, ids });
	}, []);

	const showSelectionNote = (text: string) => {
		window.clearTimeout(timers.current.note);
		setSelectionNote(text);
		timers.current.note = window.setTimeout(() => setSelectionNote(null), 5000);
	};

	/** A new filter or search shows other sheets: nothing hidden may stay selected. */
	const dropSelection = () => {
		const current = selectionRef.current;
		const count = current.all ? totalRef.current : current.ids.size;
		if (!count) return;
		clearSelection();
		showSelectionNote(`${plural(count, "sheet")} ${count === 1 ? "was" : "were"} unselected because the list changed.`);
	};

	const changeFilter = (key: FilterKey) => {
		if (key === filter) return;
		dropSelection();
		setFilter(key);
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

	const selectionPayload = (): SheetSelection =>
		selection.all ? { filter: currentFilter() } : { items: rows.filter((row) => selection.ids.has(row.i)).map((row) => row.i) };

	// Stable callbacks for the memoised rows (a click on one row re-renders only that row).
	const rowActionsRef = useRef<RowActions>(null!);
	rowActionsRef.current = {
		open: (i) => setSelectedIndex(i),
		openCell: (i, column) => {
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

	const afterBulk = (result: RunCounts) => {
		setSummary((current) => (current ? withCounts(current, result) : current));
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
			toast("success", `Exported ${plural(result.count, "sheet")}`, `Excel and CSV saved in the results folder as “${result.name}”.`, {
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
			const names = selection.all ? (await runSheetFiles(dir, currentFilter())).files : rows.filter((row) => selection.ids.has(row.i)).map((row) => row.file);
			await copyText(names.join("\n"));
			toast("success", `Copied ${plural(names.length, "file name")}`, "One per line, ready to paste.");
		} catch (error) {
			toast("error", "File names were not copied", errorMessage(error));
		} finally {
			setBulkBusy(null);
		}
	};

	// ------------------------------------------------------- other actions

	const doExport = async () => {
		setExporting(true);
		// Refresh every file this run already has (plus the formats chosen in
		// Settings), so no stale Excel/Access file is left behind.
		const files = summary?.files ?? {};
		const formats = Array.from(new Set(["csv", ...prefs.formats, ...(files.xlsx ? ["xlsx"] : []), ...(files.accdb ? ["accdb"] : [])]));
		const names = formats.map((format) => ({ csv: "CSV", xlsx: "Excel", accdb: "Access" })[format] ?? format);
		try {
			await queue.idle(); // the files must include the edit made a moment ago
			await exportRun(dir, formats);
			toast("success", "Result files updated", `${names.join(names.length > 2 ? ", " : " and ")} now include every correction.`);
			void reload();
		} catch (error) {
			toast("error", "Export failed", errorMessage(error));
		} finally {
			setExporting(false);
		}
	};

	const readHandwriting = async () => {
		try {
			const job = await startRunHandwriting(dir, prefs.infoThreads, prefs.formats);
			setHwJob(job);
			const finished = await waitForJob(job.id, setHwJob, 800);
			if (finished.state === "done") {
				toast("success", "Handwriting read", "The handwriting columns and result files were updated.");
				setImageVersion((value) => value + 1);
				void reload();
				refreshRows();
			} else if (finished.state === "error") toast("error", "Handwriting reading failed", finished.error ?? "");
		} catch (error) {
			toast("error", "Could not start handwriting reading", errorMessage(error));
		}
	};

	// Keyboard: J/K or arrows move between sheets; V marks verified; X ticks the
	// open sheet; Ctrl/Cmd+A in the table ticks every row; Esc clears the ticks.
	useEffect(() => {
		const onKey = (event: KeyboardEvent) => {
			const target = event.target instanceof Element ? event.target : null;
			const inTable = Boolean(target && tableRef.current?.contains(target));
			if ((event.ctrlKey || event.metaKey) && !event.altKey && !event.shiftKey && event.key.toLowerCase() === "a" && inTable) {
				event.preventDefault();
				selectAllOnPage();
				return;
			}
			if (target?.closest(TYPING_TARGET)) return;
			// Ctrl/Cmd/Alt combinations (Ctrl+V paste, Ctrl+J…) are not review shortcuts.
			if (event.ctrlKey || event.metaKey || event.altKey) return;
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
			} else if (event.key === "x" && detail && rows.some((row) => row.i === detail.i)) {
				event.preventDefault();
				toggleRow(detail.i, false);
			}
		};
		window.addEventListener("keydown", onKey);
		return () => window.removeEventListener("keydown", onKey);
	}); // eslint-disable-line react-hooks/exhaustive-deps

	const tableColumns = useMemo(() => (summary ? pickTableColumns(summary) : []), [summary?.summary, summary?.questions]); // eslint-disable-line react-hooks/exhaustive-deps
	const questionColumns = useMemo(() => new Set(summary?.questions.map((q) => q.column) ?? []), [summary?.questions]);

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

	const counts = summary.statusCounts;
	const filterCount = (key: FilterKey): number | null => {
		if (key === "all") return summary.summary.counts.total;
		if (key === "attention") return counts.review + counts.error;
		if (key === "error") return counts.error;
		if (key === "edited") return summary.reviewedCount;
		return summary.issueCounts[key] ?? 0;
	};
	// The active filter stays visible even when its count drops to zero.
	const visibleFilters = FILTERS.filter((item) => ["all", "attention", "error", "edited"].includes(item.key) || item.key === filter || (filterCount(item.key) ?? 0) > 0);

	const selecting = selectionCount > 0;

	return (
		<div className="page full">
			{/* While sheets are ticked, the top bar becomes the bulk-action bar: same
			    height (the table never shifts under the pointer), filters stay usable. */}
			<div className={`topbar ${selecting ? "bulk-mode" : ""}`}>
				{selecting ? (
					<BulkBar
						count={selectionCount}
						allMatching={selection.all}
						canSelectAllMatching={!selection.all && allOnPageChecked && total > rows.length}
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
							<IconButton label="All results" onClick={() => navigate("results")}>
								<CaretLeft size={16} />
							</IconButton>
							<h1 className="truncate">{baseName(summary.summary.outputDir)}</h1>
							<span className="crumb">{summary.summary.templateName}</span>
						</div>
						<div className="topbar-actions">
							<div className="review-counts">
								<span className="badge ok">{formatNumber(counts.ok)} OK</span>
								<span className="badge review">{formatNumber(counts.review)} to review</span>
								{counts.error > 0 && <span className="badge error">{formatNumber(counts.error)} {counts.error === 1 ? "error" : "errors"}</span>}
							</div>
							{summary.handwritingZones.length > 0 && (
								<Button size="sm" icon={<Signature size={14} />} onClick={readHandwriting} disabled={hwJob?.state === "running"}>
									{hwJob?.state === "running" ? `Reading ${hwJob.progress.done}/${hwJob.progress.total || "…"}` : "Read handwriting"}
								</Button>
							)}
							<Button size="sm" icon={<ChartBar size={14} />} onClick={() => navigate("evaluate", { dir })}>
								Grade
							</Button>
							<Button size="sm" variant="primary" icon={<ArrowClockwise size={14} />} onClick={doExport} loading={exporting}>
								Save result files
							</Button>
							<Menu
								trigger={(props) => (
									<IconButton label="Open files" {...props}>
										<FolderOpen size={16} />
									</IconButton>
								)}
							>
								{(close) => (
									<>
										<button type="button" onClick={() => (close(), openRunPath(dir, "folder"))}>
											<FolderOpen size={15} /> Open results folder
										</button>
										{summary.files.xlsx && (
											<button type="button" onClick={() => (close(), openRunPath(dir, "xlsx"))}>
												<FileXls size={15} /> Open Excel
											</button>
										)}
										{summary.files.csv && (
											<button type="button" onClick={() => (close(), openRunPath(dir, "csv"))}>
												<FileCsv size={15} /> Open CSV
											</button>
										)}
										{summary.files.accdb && (
											<button type="button" onClick={() => (close(), openRunPath(dir, "accdb"))}>
												<Database size={15} /> Open Access database
											</button>
										)}
									</>
								)}
							</Menu>
						</div>
					</>
				)}
			</div>
			{hwJob?.state === "running" && <ProgressBar value={hwJob.progress.done} max={Math.max(1, hwJob.progress.total)} thin label="Handwriting progress" />}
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
							{visibleFilters.map((item) => (
								<button key={item.key} type="button" className="chip" aria-pressed={filter === item.key} onClick={() => changeFilter(item.key)}>
									{item.label}
									<span className="count">{formatNumber(filterCount(item.key) ?? 0)}</span>
								</button>
							))}
						</div>
						{selectionNote && !selecting && (
							<div className="selection-note" role="status">
								<Info size={13} weight="fill" /> {selectionNote}
							</div>
						)}
					</div>
					<div className="review-table" ref={tableRef} tabIndex={0} aria-label="Sheets">
						{rows.length ? (
							<table className="table grid-table selectable">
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
											<th key={column} className={questionColumns.has(column) ? "q-col" : ""} title={column}>
												{column}
											</th>
										))}
									</tr>
								</thead>
								<tbody>
									{rows.map((row) => (
										<SheetTableRow key={row.i} row={row} columns={tableColumns} current={row.i === selectedIndex} checked={selection.all || selection.ids.has(row.i)} actions={rowActions} />
									))}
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
						{total > rows.length && <div className="table-more small muted">Showing the first {formatNumber(rows.length)} of {formatNumber(total)}. Narrow the filter or search to see others.</div>}
					</div>
				</section>
				<section className="review-sheet-pane">
					{detail ? (
						<>
							<div className="sheet-head">
								<div className="row grow">
									<IconButton label="Previous sheet" data-tip-key="K" size="sm" onClick={() => go(-1)} disabled={position <= 0}>
										<ArrowUp size={15} />
									</IconButton>
									<IconButton label="Next sheet" data-tip-key="J" size="sm" onClick={() => go(1)} disabled={position < 0 || position >= rows.length - 1}>
										<ArrowDown size={15} />
									</IconButton>
									<div className="col grow" style={{ gap: 0 }}>
										<strong className="truncate" title={detail.path}>
											{detail.file}
										</strong>
										<span className="xsmall muted">
											{position + 1} of {formatNumber(total)} · {detail.folder}
										</span>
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
				initialColumn={selectedColumn}
				onApply={(column, value) => runBulk("set", { [column]: value })}
			/>
		</div>
	);
}

/** One table row. Memoised: ticking or opening a sheet re-renders that row only, even with 400 rows of 60 columns. */
const SheetTableRow = memo(function SheetTableRow({ row, columns, current, checked, actions }: { row: SheetRow; columns: string[]; current: boolean; checked: boolean; actions: RowActions }) {
	const issueCols = new Set(row.issues.map((item) => item.col));
	const editedCols = new Set(row.edited);
	// Ctrl/Cmd+click on a row ticks it, Shift+click ticks a range, as with the boxes.
	const ticking = (event: React.MouseEvent) => event.ctrlKey || event.metaKey || event.shiftKey;
	return (
		<tr
			data-sheet={row.i}
			className={`${current ? "selected" : ""}${checked ? " checked" : ""}`}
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
					{row.values[column] || <span className="blank-dot">·</span>}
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

type TypedValue = { i: number; column: string; raw: string; options: ColumnOptions | null; saved: string; upper?: boolean };

/**
 * Edits apply at once: a bubble click saves immediately; a typed value saves
 * on Enter, when the field loses focus, when another field or sheet is
 * opened, or by itself 0.5 s after typing stops. Esc puts back the saved value.
 */
function FieldEditor({
	summary,
	detail,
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
			if (stillHere) setInputError(hint);
			else live.current.onInvalid(job.column, `“${job.raw.trim()}” is not a valid answer. ${hint}`);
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
					{item.msg}
					{detail.status === "error" && " You can still type the values by hand and mark the sheet verified."}
				</Notice>
			))}
			<div className="row between">
				<div className="row">
					<IconButton label="Previous field" size="sm" onClick={() => move(-1)} disabled={columnIndex <= 0}>
						<CaretLeft size={14} />
					</IconButton>
					<strong className="editor-column">{column}</strong>
					<IconButton label="Next field" data-tip-key="Enter" size="sm" onClick={() => move(1)} disabled={columnIndex >= columns.length - 1}>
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
					{item.msg}
				</p>
			))}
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
				Click a bubble or type a value: changes save by themselves. <kbd>Enter</kbd> moves to the next field, <kbd>Esc</kbd> undoes typing. <kbd>J</kbd>/<kbd>K</kbd> change sheet, <kbd>V</kbd> marks it verified.
			</p>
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
