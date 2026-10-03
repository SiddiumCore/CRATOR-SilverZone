import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
	ArrowClockwise,
	ArrowDown,
	ArrowUp,
	CaretLeft,
	CaretRight,
	ChartBar,
	CheckCircle,
	Database,
	FileCsv,
	FileXls,
	FolderOpen,
	FolderSimplePlus,
	ListChecks,
	MagnifyingGlass,
	Signature,
	Trash,
	X,
} from "@phosphor-icons/react";
import { errorMessage } from "../api/http";
import {
	editSheet,
	exportRun,
	forgetRun,
	listRuns,
	openRun,
	openRunPath,
	runSheet,
	runSheets,
	runSummary,
	sheetImageUrl,
	startRunHandwriting,
	waitForJob,
	type Job,
	type RunEntry,
	type RunSummary,
	type SheetDetail,
	type SheetRow,
} from "../api/platform";
import { SheetViewer, parseMarked, type ViewerFocus } from "../components/SheetViewer";
import { navigate, type Route } from "../lib/router";
import { formatDate, formatNumber, middleTruncate, useApp } from "../lib/store";
import { Button, EmptyState, IconButton, Menu, Notice, Panel, ProgressBar, StatusBadge, useConfirm } from "../ui";

type FilterKey = "all" | "attention" | "review" | "error" | "multi" | "low_conf" | "unread" | "duplicate" | "incomplete" | "blank" | "edited";

const FILTERS: Array<{ key: FilterKey; label: string; status?: string; issue?: string }> = [
	{ key: "all", label: "All" },
	{ key: "attention", label: "Needs attention", status: "review,error" },
	{ key: "error", label: "Errors", status: "error" },
	{ key: "multi", label: "Multiple marks", issue: "multi" },
	{ key: "low_conf", label: "Unclear marks", issue: "low_conf" },
	{ key: "incomplete", label: "Incomplete IDs", issue: "incomplete" },
	{ key: "unread", label: "Codes not read", issue: "unread" },
	{ key: "duplicate", label: "Duplicate IDs", issue: "duplicate" },
	{ key: "blank", label: "Required blanks", issue: "blank" },
	{ key: "edited", label: "Edited", issue: "edited" },
];

const PAGE_SIZE = 400;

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
	const { toast } = useApp();
	const confirm = useConfirm();
	const [runs, setRuns] = useState<RunEntry[] | null>(null);
	const [opening, setOpening] = useState(false);
	const load = useCallback(() => {
		listRuns()
			.then((response) => setRuns(response.runs))
			.catch((error) => {
				setRuns([]);
				toast("error", "Results could not be listed", errorMessage(error));
			});
	}, [toast]);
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

function ReviewView({ dir, initialFilter, initialQuery = "", initialColumn = null }: { dir: string; initialFilter: FilterKey; initialQuery?: string; initialColumn?: string | null }) {
	const { toast, setReviewCount, prefs } = useApp();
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
	const tableRef = useRef<HTMLDivElement>(null);
	// A cell click selects a sheet AND a column; keep that column when the sheet loads.
	const pendingColumn = useRef<string | null>(initialColumn);
	const positionRef = useRef(0);

	const reload = useCallback(async () => {
		try {
			const next = await runSummary(dir);
			setSummary(next);
			setReviewCount(next.statusCounts.review + next.statusCounts.error);
			setLoadError(null);
		} catch (error) {
			setLoadError(errorMessage(error));
		}
	}, [dir, setReviewCount]);

	useEffect(() => {
		void reload();
	}, [reload]);

	const loadRows = useCallback(async () => {
		if (!summary) return;
		setLoadingRows(true);
		const spec = FILTERS.find((item) => item.key === filter)!;
		try {
			const response = await runSheets(dir, { status: spec.status, issue: spec.issue, q: query, limit: PAGE_SIZE });
			setRows(response.sheets);
			setTotal(response.total);
			if (response.sheets.length && (selectedIndex === null || !response.sheets.some((row) => row.i === selectedIndex))) {
				// The fixed sheet left the filtered list: continue with the sheet that
				// now sits at its position (the next one), not the first row.
				const at = Math.min(response.sheets.length - 1, Math.max(0, positionRef.current));
				setSelectedIndex(response.sheets[at].i);
			}
			if (!response.sheets.length) setSelectedIndex(null);
		} catch (error) {
			toast("error", "Sheets could not be loaded", errorMessage(error));
		} finally {
			setLoadingRows(false);
		}
	}, [dir, filter, query, summary, toast]); // eslint-disable-line react-hooks/exhaustive-deps

	useEffect(() => {
		const timer = window.setTimeout(loadRows, query ? 220 : 0);
		return () => window.clearTimeout(timer);
	}, [loadRows, query]);

	useEffect(() => {
		if (selectedIndex === null) {
			setDetail(null);
			return;
		}
		let cancelled = false;
		runSheet(dir, selectedIndex)
			.then((sheet) => {
				if (cancelled) return;
				setDetail(sheet);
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
	}, [dir, selectedIndex, toast]);

	const columns = summary?.summary.columns ?? [];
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

	const applyEdit = async (values: Record<string, string>, verified?: boolean): Promise<boolean> => {
		if (!detail) return false;
		try {
			const response = await editSheet(dir, detail.i, values, verified);
			const updated = response.sheet;
			setRows((current) => current.map((row) => (row.i === updated.i ? { ...row, ...updated } : row)));
			setDetail((current) => (current ? { ...current, ...updated } : current));
			void reload();
			return true;
		} catch (error) {
			toast("error", "Change not saved", errorMessage(error));
			return false;
		}
	};

	const doExport = async () => {
		setExporting(true);
		// Refresh every file this run already has (plus the formats chosen in
		// Settings), so no stale Excel/Access file is left behind.
		const files = summary?.files ?? {};
		const formats = Array.from(new Set(["csv", ...prefs.formats, ...(files.xlsx ? ["xlsx"] : []), ...(files.accdb ? ["accdb"] : [])]));
		const names = formats.map((format) => ({ csv: "CSV", xlsx: "Excel", accdb: "Access" })[format] ?? format);
		try {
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
				void loadRows();
			} else if (finished.state === "error") toast("error", "Handwriting reading failed", finished.error ?? "");
		} catch (error) {
			toast("error", "Could not start handwriting reading", errorMessage(error));
		}
	};

	// Keyboard: J/K or arrows move between sheets; V marks verified.
	useEffect(() => {
		const onKey = (event: KeyboardEvent) => {
			const target = event.target as HTMLElement;
			if (target.closest("input, textarea, select, [contenteditable], [role='dialog']")) return;
			// Ctrl/Cmd/Alt combinations (Ctrl+V paste, Ctrl+J…) are not review shortcuts.
			if (event.ctrlKey || event.metaKey || event.altKey) return;
			if (event.key === "j" || event.key === "ArrowDown" || event.key === "PageDown") {
				event.preventDefault();
				go(1);
			} else if (event.key === "k" || event.key === "ArrowUp" || event.key === "PageUp") {
				event.preventDefault();
				go(-1);
			} else if (event.key === "v" && detail) {
				event.preventDefault();
				void applyEdit({}, !detail.verified);
			}
		};
		window.addEventListener("keydown", onKey);
		return () => window.removeEventListener("keydown", onKey);
	}); // eslint-disable-line react-hooks/exhaustive-deps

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
	const tableColumns = pickTableColumns(summary);

	return (
		<div className="page full">
			<div className="topbar">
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
					{summary.handwritingZones.some((zone) => zone.engine !== "local") && (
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
			</div>
			{hwJob?.state === "running" && <ProgressBar value={hwJob.progress.done} max={Math.max(1, hwJob.progress.total)} thin label="Handwriting progress" />}
			<div className="review-layout">
				<section className="review-table-pane">
					<div className="review-toolbar">
						<div className="search-box">
							<MagnifyingGlass size={15} />
							<input className="input sm" placeholder="Search file or ID" value={query} onChange={(event) => setQuery(event.target.value)} />
							{query && (
								<IconButton label="Clear search" size="sm" onClick={() => setQuery("")}>
									<X size={13} />
								</IconButton>
							)}
						</div>
						<div className="chip-row" role="group" aria-label="Filter sheets">
							{visibleFilters.map((item) => (
								<button key={item.key} type="button" className="chip" aria-pressed={filter === item.key} onClick={() => setFilter(item.key)}>
									{item.label}
									<span className="count">{formatNumber(filterCount(item.key) ?? 0)}</span>
								</button>
							))}
						</div>
					</div>
					<div className="review-table" ref={tableRef}>
						{rows.length ? (
							<table className="table grid-table">
								<thead>
									<tr>
										<th className="sticky-col-1">Sheet</th>
										<th className="sticky-col-2">Status</th>
										{tableColumns.map((column) => (
											<th key={column} className={summary.questions.some((q) => q.column === column) ? "q-col" : ""} title={column}>
												{column}
											</th>
										))}
									</tr>
								</thead>
								<tbody>
									{rows.map((row) => {
										const issueCols = new Set(row.issues.map((item) => item.col));
										const editedCols = new Set(row.edited);
										return (
											<tr key={row.i} data-sheet={row.i} className={row.i === selectedIndex ? "selected" : ""} onClick={() => setSelectedIndex(row.i)}>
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
												{tableColumns.map((column) => (
													<td
														key={column}
														className={`cell ${issueCols.has(column) ? "cell-issue" : ""} ${editedCols.has(column) ? "cell-edited" : ""}`}
														onClick={(event) => {
															event.stopPropagation();
															if (row.i !== selectedIndex) pendingColumn.current = column;
															setSelectedIndex(row.i);
															setSelectedColumn(column);
															setFocus({ column, nonce: Date.now() });
														}}
													>
														{row.values[column] || <span className="blank-dot">·</span>}
													</td>
												))}
											</tr>
										);
									})}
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
									<IconButton label="Previous sheet (K)" size="sm" onClick={() => go(-1)} disabled={position <= 0}>
										<ArrowUp size={15} />
									</IconButton>
									<IconButton label="Next sheet (J)" size="sm" onClick={() => go(1)} disabled={position < 0 || position >= rows.length - 1}>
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
								<Button size="sm" variant={detail.verified ? "subtle" : "default"} icon={<CheckCircle size={14} weight={detail.verified ? "fill" : "regular"} />} onClick={() => applyEdit({}, !detail.verified)}>
									{detail.verified ? "Verified" : "Mark verified (V)"}
								</Button>
							</div>
							<div className="sheet-body">
								<SheetViewer
									imageUrl={sheetImageUrl(dir, detail.i, 1240, detail.aligned, imageVersion)}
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
								<FieldEditor summary={summary} detail={detail} selectedColumn={selectedColumn} onSelectColumn={(column) => { setSelectedColumn(column); setFocus({ column, nonce: Date.now() }); }} onSave={applyEdit} />
							</div>
						</>
					) : (
						<EmptyState icon={<ListChecks size={22} />} title="Select a sheet">
							Pick a row to see the scan with every detected mark.
						</EmptyState>
					)}
				</section>
			</div>
		</div>
	);
}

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

/** Upper-case and check a typed answer against a question's options; null when invalid. */
function normalizeOptionInput(raw: string, options: string[]): string | null {
	const text = raw.replace(/[\s,+]/g, "");
	if (!text) return "";
	const byUpper = new Map(options.map((option) => [option.toUpperCase(), option]));
	const sorted = [...byUpper.keys()].sort((a, b) => b.length - a.length);
	const picked = new Set<string>();
	let rest = text.toUpperCase();
	while (rest) {
		const hit = sorted.find((option) => rest.startsWith(option));
		if (!hit) return null;
		picked.add(byUpper.get(hit)!);
		rest = rest.slice(hit.length);
	}
	return options.filter((option) => picked.has(option)).join("");
}

function FieldEditor({ summary, detail, selectedColumn, onSelectColumn, onSave }: { summary: RunSummary; detail: SheetDetail; selectedColumn: string | null; onSelectColumn: (column: string) => void; onSave: (values: Record<string, string>, verified?: boolean) => Promise<boolean> }) {
	const [draft, setDraft] = useState("");
	const [inputError, setInputError] = useState<string | null>(null);
	const inputRef = useRef<HTMLInputElement>(null);
	const columns = summary.summary.columns;
	const column = selectedColumn && columns.includes(selectedColumn) ? selectedColumn : columns[0];
	const options = useMemo(() => {
		for (const field of summary.overlay.fields) {
			if (field.joined) continue;
			const item = field.items.find((entry) => entry.column === column);
			if (item) return { values: item.bubbles.map((bubble) => bubble.value), multi: field.multi };
		}
		return null;
	}, [summary.overlay, column]);
	const issues = detail.issues.filter((item) => item.col === column);
	const sheetIssues = detail.issues.filter((item) => !item.col);
	const value = detail.values[column] ?? "";
	const columnIndex = columns.indexOf(column);

	useEffect(() => {
		setDraft(value);
		setInputError(null);
	}, [value, column, detail.i]);

	/** Save a value; resolves false when it is invalid or the save failed. */
	const commit = async (raw: string): Promise<boolean> => {
		let next = raw;
		if (options) {
			const normalized = normalizeOptionInput(raw, options.values);
			if (normalized === null) {
				setInputError(`Use ${options.values.join(", ")}${options.multi ? " (one or more)" : ""}, or leave it blank.`);
				return false;
			}
			next = normalized;
		}
		setInputError(null);
		if (next === value) {
			setDraft(next);
			return true;
		}
		return onSave({ [column]: next });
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
					<IconButton label="Next field" size="sm" onClick={() => move(1)} disabled={columnIndex >= columns.length - 1}>
						<CaretRight size={14} />
					</IconButton>
				</div>
				{detail.edited.includes(column) && <span className="badge info">Edited</span>}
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
								onClick={() => {
									let next: string;
									if (options.multi) {
										const set = new Set(chosen);
										if (set.has(option)) set.delete(option);
										else set.add(option);
										next = options.values.filter((item) => set.has(item)).join("");
									} else {
										// On a double-marked question, clicking one marked option keeps
										// just that option; clicking the only marked option clears it.
										next = isOn && chosen.size === 1 ? "" : option;
									}
									void commit(next);
								}}
							>
								{option}
							</button>
						);
					})}
					<button type="button" className="option-clear" onClick={() => void commit("")} disabled={!value}>
						Clear
					</button>
				</div>
			) : null}
			<div className="row">
				<input
					ref={inputRef}
					className="input mono grow"
					value={draft}
					onChange={(event) => (setDraft(event.target.value), setInputError(null))}
					onKeyDown={(event) => {
						if (event.key === "Enter") {
							// Move on only when the value was accepted and saved.
							void commit(draft.trim()).then((ok) => ok && move(1));
						}
						if (event.key === "Escape") (setDraft(value), setInputError(null));
					}}
					aria-label={`Value for ${column}`}
					aria-invalid={inputError ? true : undefined}
					placeholder="blank"
				/>
				<Button size="sm" onClick={() => void commit(draft.trim())} disabled={draft.trim() === value}>
					Save
				</Button>
			</div>
			{inputError && <p className="field-error small">{inputError}</p>}
			<p className="xsmall muted">
				Click a bubble or type a value, then press <kbd>Enter</kbd> to save and move on. <kbd>J</kbd>/<kbd>K</kbd> change sheet, <kbd>V</kbd> marks it verified.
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
