import { useEffect, useMemo, useRef, useState } from "react";
import { ArrowSquareOut, CaretLeft, CaretRight, ChartBar, CornersOut, DownloadSimple, Exam, FileCsv, FilePdf, FileXls, FolderOpen, Images, ListChecks, MagnifyingGlass, X } from "@phosphor-icons/react";
import { checkedSheetUrl, evalStudent, evalStudents, fetchCheckedSheet, openEvalOutput, studentReviewHref, type EvalContext, type EvalItem, type EvalResult, type StudentDetail, type StudentRow } from "../api/evaluate";
import { ApiError, errorMessage } from "../api/http";
import { pickFolder, type Job } from "../api/platform";
import { href } from "../lib/router";
import { sayFolderWindowOpen } from "../lib/folderWindow";
import { formatDate, formatNumber, useApp } from "../lib/store";
import { BubbleCheck, Button, DefaultsButton, Dialog, EmptyState, IconButton, Notice, Panel, PathPicker, ProgressBar, Segmented, Spinner } from "../ui";
import { ImageLightbox } from "../components/ImageLightbox";
import { ZoomableImage } from "../components/ZoomableImage";
import { DEFAULT_OUTPUTS, sameValue } from "./defaults";
import { useRestoreDefaults } from "../components/defaults";
import { HBars, Histogram, ItemMap, OptionShares, SectionBars } from "./charts";
import { FLAG_TEXT, STUDENT_FLAG_TEXT, answerText, num, pct, questionLabel, sharePct } from "./model";

export type OutputOptions = { xlsx: boolean; csv: boolean; report: boolean; studentReports: boolean; checkedSheets: boolean };

export type StudentFilter = "" | "pass" | "fail" | "flagged";
/** The Students list as the Evaluate URL keeps it: the open student, search, filter and page. */
export type StudentsView = { student: number | null; q: string; filter: StudentFilter; offset: number };
/**
 * Connects the Students list to the Evaluate URL. `initial` is the list to
 * restore (after a reload or Back), until `restored` says it was used; `write`
 * updates the URL in place.
 */
export type StudentsViewLink = { initial: () => StudentsView | null; restored: () => void; write: (patch: Partial<StudentsView>) => void };

/** Where grading saves its files: null = the results folder. */
export type OutputFolder = { value: string | null; set: (dir: string | null) => void; resultsDir: string };
/** The student details at the top of each checked sheet (the live settings), and the way to change them. */
export type SheetTop = { columns: string[]; change: () => void };

export function ResultsTab({
	context,
	result,
	loading,
	job,
	outputs,
	setOutputs,
	folder,
	studentsView,
	onGrade,
	onCancel,
	canGrade,
	gradeBlocker,
	sheetTop,
}: {
	context: EvalContext;
	result: EvalResult | null;
	loading: boolean;
	job: Job | null;
	outputs: OutputOptions;
	setOutputs: (next: OutputOptions) => void;
	folder: OutputFolder;
	studentsView: StudentsViewLink;
	onGrade: () => void;
	onCancel: () => void;
	canGrade: boolean;
	gradeBlocker: string | null;
	sheetTop: SheetTop;
}) {
	const running = job?.state === "running";
	if (running) {
		return (
			<div className="page-inner narrow">
				<Panel
					title="Grading"
					subtitle={job.message || "Starting"}
					actions={
						<Button size="sm" variant="ghost" onClick={onCancel}>
							Cancel
						</Button>
					}
				>
					<div className="col gap-3">
						<ProgressBar value={job.progress.done} max={Math.max(1, job.progress.total)} indeterminate={!job.progress.total} label="Grading progress" />
						<p className="small muted">Scoring {formatNumber(context.sheets ?? 0)} sheets and writing the files you chose. Large batches with report cards or checked sheets take a few minutes; you can keep working elsewhere.</p>
					</div>
				</Panel>
			</div>
		);
	}
	if (loading) {
		return (
			<div className="page-inner">
				<div className="skeleton" style={{ height: 96 }} />
				<div className="skeleton" style={{ height: 280 }} />
			</div>
		);
	}
	if (!result) {
		return (
			<div className="page-inner narrow">
				<Panel>
					<EmptyState icon={<ChartBar size={28} />} title="Not graded yet" actions={<Button variant="primary" onClick={onGrade} disabled={!canGrade}>Grade {formatNumber(context.sheets ?? 0)} sheets</Button>}>
						{gradeBlocker ?? "Set up the answer key and marking, then grade. You get an Excel results file with ranks, an analysis PDF with charts, and this dashboard."}
					</EmptyState>
					<OutputChooser outputs={outputs} setOutputs={setOutputs} folder={folder} sheetTop={sheetTop} />
				</Panel>
			</div>
		);
	}
	return <Dashboard context={context} result={result} outputs={outputs} setOutputs={setOutputs} folder={folder} studentsView={studentsView} onGrade={onGrade} canGrade={canGrade} sheetTop={sheetTop} />;
}

/** Same folder (Windows paths: case and trailing slashes do not matter). */
const samePath = (a: string, b: string) => a.replace(/[\\/]+$/, "").replace(/\//g, "\\").toLowerCase() === b.replace(/[\\/]+$/, "").replace(/\//g, "\\").toLowerCase();

function OutputChooser({ outputs, setOutputs, folder, sheetTop }: { outputs: OutputOptions; setOutputs: (next: OutputOptions) => void; folder: OutputFolder; sheetTop: SheetTop }) {
	const { toast } = useApp();
	const restoreDefaults = useRestoreDefaults();
	const [picking, setPicking] = useState(false);
	const choose = async () => {
		setPicking(true);
		try {
			const response = await pickFolder("Choose where to save the grading files");
			if (!response.path) return;
			if (/[\\/]\.crator([\\/]|$)/i.test(response.path)) {
				toast("error", "Choose another folder", "Files cannot be saved inside a .crator folder (CRATOR's own records).");
				return;
			}
			folder.set(samePath(response.path, folder.resultsDir) ? null : response.path);
		} catch (error) {
			if (sayFolderWindowOpen(error, toast)) return;
			if (!(error instanceof ApiError && error.status === 400)) toast("error", "Could not choose a folder", errorMessage(error));
		} finally {
			setPicking(false);
		}
	};
	return (
		<div className="output-chooser">
			<div className="output-chooser-head">
				<span className="xsmall muted strong">FILES TO WRITE</span>
				<DefaultsButton
					onClick={() => {
						const previous = outputs;
						const previousFolder = folder.value;
						restoreDefaults(
							() => {
								setOutputs({ ...DEFAULT_OUTPUTS });
								folder.set(null);
							},
							() => {
								setOutputs(previous);
								folder.set(previousFolder);
							},
						);
					}}
					isDefault={sameValue(outputs, DEFAULT_OUTPUTS) && !folder.value}
					what="the files to write and their folder"
				/>
			</div>
			<div className="row wrap" style={{ gap: 16 }}>
				<BubbleCheck square checked={outputs.xlsx} onChange={(xlsx) => setOutputs({ ...outputs, xlsx })} label="Excel results" />
				<BubbleCheck square checked={outputs.csv} onChange={(csv) => setOutputs({ ...outputs, csv })} label="CSV" />
				<BubbleCheck square checked={outputs.report} onChange={(report) => setOutputs({ ...outputs, report })} label="Analysis PDF" />
				<BubbleCheck square checked={outputs.studentReports} onChange={(studentReports) => setOutputs({ ...outputs, studentReports })} label="Student report cards (PDF)" />
				<BubbleCheck square checked={outputs.checkedSheets} onChange={(checkedSheets) => setOutputs({ ...outputs, checkedSheets })} label="Checked sheets (images)" />
			</div>
			<p className="xsmall muted output-hint">
				Checked sheets: one JPG per student, the scan with right and wrong answers, the correct answers and the marks drawn on it. Off by default: it writes an image for every sheet.
			</p>
			{outputs.checkedSheets && (
				// The student details printed at the top of each sheet, with a way to change them.
				<p className="small output-hint sheet-top">
					<span className="muted">Top of each sheet:</span>{" "}
					{sheetTop.columns.length ? (
						sheetTop.columns.slice(0, 3).map((column, index) => (
							<span key={column}>
								{index > 0 && <span className="muted"> · </span>}
								{index === 0 ? <strong>{column}</strong> : column}
							</span>
						))
					) : (
						<span>the template's name and roll number</span>
					)}{" "}
					<button type="button" className="link-button" onClick={sheetTop.change}>
						Change
					</button>
				</p>
			)}
			<div className="output-folder">
				<span className="small strong">Save files in</span>
				<PathPicker value={folder.value} placeholder="This results folder (default)" onPick={() => void choose()} onClear={() => folder.set(null)} buttonLabel="Change" loading={picking} />
			</div>
		</div>
	);
}

type OpenTarget = "xlsx" | "csv" | "pdf" | "studentPdf" | "checked" | "folder";

function Dashboard({ context, result, outputs, setOutputs, folder, studentsView, onGrade, canGrade, sheetTop }: { context: EvalContext; result: EvalResult; outputs: OutputOptions; setOutputs: (next: OutputOptions) => void; folder: OutputFolder; studentsView: StudentsViewLink; onGrade: () => void; canGrade: boolean; sheetTop: SheetTop }) {
	const { toast } = useApp();
	const summary = result.summary;
	const stats = summary.stats;
	const paths = result.last?.paths ?? {};
	// Where the last grading saved its files (older records: the results folder).
	const savedIn = result.last ? result.last.outputDir || context.dir : null;
	const [selectedItem, setSelectedItem] = useState<string | null>(null);
	const open = async (which: OpenTarget) => {
		try {
			await openEvalOutput(context.dir, which);
		} catch (error) {
			toast("error", which === "folder" || which === "checked" ? "Could not open the folder" : "Could not open the file", errorMessage(error));
		}
	};
	const gradeItems = result.grades.bands.length
		? [
				...[...result.grades.bands].sort((a, b) => b.min - a.min).map((band) => ({ label: band.grade, value: result.grades.counts[band.grade] ?? 0 })),
				...(result.grades.ungraded ? [{ label: "No grade", value: result.grades.ungraded, tone: "muted" }] : []),
			]
		: [];
	// Every note the "Grading finished" toast counted: the scoring notes plus the
	// grading record's (settings and file-writing problems such as a PDF that failed).
	const warnings = Array.from(new Set([...result.warnings, ...(result.last?.warnings ?? [])].filter(Boolean)));
	// Cronbach's alpha, or KR-20 when alpha cannot be computed.
	const reliability = summary.reliability;
	const coefficient = reliability?.alpha ?? reliability?.kr20 ?? null;
	const reliabilityNote = coefficient === null ? "needs more students" : `${coefficient >= 0.8 ? "consistent test" : coefficient >= 0.6 ? "acceptable" : "low consistency"}${reliability?.alpha === null || reliability?.alpha === undefined ? " (KR-20)" : ""}`;
	return (
		<div className="page-inner wide">
			<div className="files-bar">
				<div className="col files-bar-info" style={{ gap: 2 }}>
					<strong>Graded {result.last?.evaluatedAt ? formatDate(result.last.evaluatedAt) : ""}</strong>
					<span className="small muted">
						{formatNumber(summary.counts.evaluated)} of {formatNumber(summary.counts.sheets)} sheets scored · max {num(summary.maxMarks, 2)} marks
					</span>
					{savedIn && (
						<span className="small muted files-bar-path" title={savedIn}>
							<span>Saved in</span>
							<span className="files-bar-dir">
								<bdi dir="ltr">{savedIn}</bdi>
							</span>
						</span>
					)}
				</div>
				<div className="row wrap">
					{paths.xlsx && (
						<Button size="sm" icon={<FileXls size={15} />} onClick={() => open("xlsx")}>
							Excel
						</Button>
					)}
					{paths.csv && (
						<Button size="sm" icon={<FileCsv size={15} />} onClick={() => open("csv")}>
							CSV
						</Button>
					)}
					{paths.pdf && (
						<Button size="sm" icon={<FilePdf size={15} />} onClick={() => open("pdf")}>
							Analysis PDF
						</Button>
					)}
					{paths.studentPdf && (
						<Button size="sm" icon={<FilePdf size={15} />} onClick={() => open("studentPdf")}>
							Report cards
						</Button>
					)}
					{paths.checked && (
						<Button size="sm" icon={<Images size={15} />} onClick={() => open("checked")} data-tip="Open the folder with one checked image per student">
							Checked sheets
						</Button>
					)}
					{savedIn && (
						<IconButton label="Open the folder with these files" onClick={() => open("folder")}>
							<FolderOpen size={16} />
						</IconButton>
					)}
				</div>
			</div>

			{warnings.length > 0 && (
				<Notice tone="warning" title={`${warnings.length} note${warnings.length === 1 ? "" : "s"} from grading`}>
					<ul className="plain-list">
						{warnings.slice(0, 6).map((warning) => (
							<li key={warning}>{warning}</li>
						))}
					</ul>
				</Notice>
			)}

			<div className="kpi-grid">
				<Kpi label="Students graded" value={formatNumber(summary.counts.evaluated)} note={summary.counts.unknownSet ? `${summary.counts.unknownSet} with an unknown set` : summary.counts.absent ? `${summary.counts.absent} absent` : `of ${formatNumber(summary.counts.sheets)} sheets`} />
				<Kpi label="Average" value={num(stats?.mean)} note={`${pct(stats?.meanPercent, 1)} of ${num(summary.maxMarks, 2)}`} tone="accent" />
				<Kpi label="Median" value={num(stats?.median)} note={pct(stats?.medianPercent, 1)} />
				<Kpi label="Highest" value={num(stats?.max)} note={`lowest ${num(stats?.min)}`} />
				{summary.pass.enabled ? (
					<Kpi label="Passed" value={sharePct(summary.pass.rate, 1)} note={`${formatNumber(summary.pass.count)} passed · ${formatNumber(summary.pass.failCount)} failed`} tone={summary.pass.rate !== null && summary.pass.rate < 50 ? "review" : "ok"} />
				) : (
					<Kpi label="Spread (SD)" value={num(stats?.sd)} note={`middle half ${num(stats?.q1, 2)}–${num(stats?.q3, 2)}`} />
				)}
				<Kpi label="Reliability" value={coefficient !== null ? num(coefficient, 2) : "-"} note={reliabilityNote} />
			</div>

			<div className="dash-grid">
				<Panel title="Score distribution" subtitle={`${formatNumber(stats?.n ?? 0)} students`}>
					{summary.histogram ? <Histogram edges={summary.histogram.edges} counts={summary.histogram.counts} mean={stats?.mean} median={stats?.median} /> : <p className="small muted">Not enough scores.</p>}
				</Panel>
				<Panel title={gradeItems.length ? "Grades" : "Score bands"} subtitle={gradeItems.length ? undefined : "Share of students per 10% band"}>
					{gradeItems.length ? (
						<HBars items={gradeItems} total={summary.counts.evaluated} />
					) : (
						<HBars items={[...summary.percentBands].reverse().map((band) => ({ label: band.label + "%", value: band.count }))} total={summary.counts.evaluated} />
					)}
				</Panel>
			</div>

			{result.sections.length > 1 && (
				<Panel title="Sections" subtitle="Average score per section, with the middle half of students shaded.">
					<SectionBars sections={result.sections} />
				</Panel>
			)}

			<QuestionsPanel items={result.items} selected={selectedItem} onSelect={setSelectedItem} />
			<StudentsPanel context={context} result={result} view={studentsView} />

			<Panel title="Grade again" subtitle="Change the key or marking in the other tabs, then grade again. Files are overwritten.">
				<div className="row between wrap" style={{ gap: 16 }}>
					<OutputChooser outputs={outputs} setOutputs={setOutputs} folder={folder} sheetTop={sheetTop} />
					<Button variant="primary" onClick={onGrade} disabled={!canGrade}>
						Grade again
					</Button>
				</div>
			</Panel>
		</div>
	);
}

function Kpi({ label, value, note, tone }: { label: string; value: string; note?: string; tone?: "accent" | "ok" | "review" }) {
	return (
		<div className={`kpi ${tone ?? ""}`}>
			<span className="kpi-label">{label}</span>
			<span className="kpi-value num">{value}</span>
			{note && <span className="kpi-note">{note}</span>}
		</div>
	);
}

// --------------------------------------------------------------- questions

function QuestionsPanel({ items, selected, onSelect }: { items: EvalItem[]; selected: string | null; onSelect: (question: string | null) => void }) {
	const [onlyFlagged, setOnlyFlagged] = useState(false);
	const [sort, setSort] = useState<"order" | "p" | "D">("order");
	const flagged = items.filter((item) => item.flags.some((flag) => ["possible_miskey", "negative_discrimination", "low_discrimination", "too_hard"].includes(flag)));
	const visible = useMemo(() => {
		const list = onlyFlagged ? flagged : items;
		if (sort === "p") return [...list].sort((a, b) => (a.p ?? 1) - (b.p ?? 1));
		if (sort === "D") return [...list].sort((a, b) => (a.D ?? 1) - (b.D ?? 1));
		return list;
	}, [flagged, items, onlyFlagged, sort]);
	const current = items.find((item) => item.question === selected) ?? null;
	return (
		<Panel
			title="Questions"
			subtitle={flagged.length ? `${flagged.length} question${flagged.length === 1 ? "" : "s"} worth a second look` : "Every question behaved well"}
			actions={
				<div className="row">
					<button type="button" className="chip" aria-pressed={onlyFlagged} onClick={() => setOnlyFlagged((value) => !value)}>
						Needs a look <span className="count">{flagged.length}</span>
					</button>
					<select className="input sm" value={sort} aria-label="Sort questions" onChange={(event) => setSort(event.target.value as typeof sort)}>
						<option value="order">Question order</option>
						<option value="p">Hardest first</option>
						<option value="D">Least discriminating first</option>
					</select>
				</div>
			}
		>
			<div className="questions-layout">
				<div className="col gap-3">
					<ItemMap items={items} selected={selected} onSelect={(question) => onSelect(question === selected ? null : question)} />
					{current ? (
						<div className="item-detail">
							<div className="row between">
								<strong>Question {questionLabel(current.question)}</strong>
								<IconButton label="Close" size="sm" onClick={() => onSelect(null)}>
									<X size={14} />
								</IconButton>
							</div>
							<p className="small muted">
								{current.section} · key {current.keys && Object.keys(current.keys).length > 1 ? Object.entries(current.keys).map(([set, key]) => `${set}: ${key}`).join(", ") : current.key ?? "-"} · {current.p === null ? "share correct -" : `${pct(current.p * 100, 0)} correct`} · discrimination {num(current.D, 2)}
							</p>
							{current.options && <OptionShares item={current} />}
							{current.flags.includes("possible_miskey") && (
								<Notice tone="warning">More strong students chose {current.miskeyOptions.join(" or ")} than the key. Check the key; drop or bonus the question from its menu in the answer key if needed.</Notice>
							)}
						</div>
					) : (
						<p className="xsmall muted">Select a question (dot or row) to see how students answered it.</p>
					)}
				</div>
				<div className="item-table-wrap">
					<table className="table item-table">
						<thead>
							<tr>
								<th>Q</th>
								<th>Key</th>
								<th>Correct</th>
								<th className="num" title="Discrimination: top 27% minus bottom 27% correct">D</th>
								<th>Answers</th>
								<th>Notes</th>
							</tr>
						</thead>
						<tbody>
							{visible.map((item) => (
								<tr key={item.question} className={`clickable-row ${selected === item.question ? "selected" : ""}`} onClick={() => onSelect(item.question === selected ? null : item.question)}>
									<td className="num strong">{questionLabel(item.question)}</td>
									<td className="num" title={item.keys ? Object.entries(item.keys).map(([set, key]) => `Set ${set}: ${key}`).join("\n") : undefined}>
										{item.keys && Object.keys(item.keys).length > 1 ? <span className="muted">by set</span> : item.key ?? "-"}
									</td>
									<td>
										<span className="p-meter" title={item.p === null ? "No share correct: the question has no answer key" : `${pct(item.p * 100, 0)} correct`}>
											<span className="p-meter-fill" style={{ width: `${Math.round((item.p ?? 0) * 100)}%` }} />
										</span>
										<span className="num small">{pct(item.p === null ? null : item.p * 100, 0)}</span>
									</td>
									<td className={`num ${item.D !== null && item.D < 0 ? "text-danger" : item.D !== null && item.D < 0.2 ? "text-warning" : ""}`}>{num(item.D, 2)}</td>
									<td>
										<OptionStrip item={item} />
									</td>
									<td>
										<span className="row wrap" style={{ gap: 4 }}>
											{item.flags
												.filter((flag) => FLAG_TEXT[flag])
												.map((flag) => (
													<span key={flag} className={`flag ${FLAG_TEXT[flag].tone}`}>
														{FLAG_TEXT[flag].label}
													</span>
												))}
										</span>
									</td>
								</tr>
							))}
						</tbody>
					</table>
				</div>
			</div>
		</Panel>
	);
}

function OptionStrip({ item }: { item: EvalItem }) {
	const options = Object.entries(item.options ?? {});
	if (!options.length) return <span className="muted small">{item.values?.slice(0, 2).map(([value, share]) => `${value} ${Math.round(share * 100)}%`).join(", ") ?? "-"}</span>;
	const keys = new Set(item.keyOptions ?? []);
	return (
		<span className="option-strip" title={options.map(([option, share]) => `${option}: ${Math.round(share * 100)}%`).join("  ")}>
			{options.map(([option, share]) => (
				<span key={option} className={`option-strip-seg ${keys.has(option) ? "key" : ""}`} style={{ flexGrow: Math.max(0.001, share) }}>
					{share >= 0.12 ? option : ""}
				</span>
			))}
			{item.blank > 0.01 && <span className="option-strip-seg blank" style={{ flexGrow: item.blank }} />}
		</span>
	);
}

// ---------------------------------------------------------------- students

const STUDENT_PAGE = 100;

/**
 * Bring `node` to the top of its scrolling area. Unlike scrollIntoView, this
 * scrolls only the nearest scrolling ancestor, so the app layout never moves.
 */
function scrollToTop(node: HTMLElement) {
	let area = node.parentElement;
	while (area && !/(auto|scroll)/.test(window.getComputedStyle(area).overflowY)) area = area.parentElement;
	if (!area) return;
	const scroller = area;
	let placed = 0;
	const place = () => {
		scroller.scrollTop += node.getBoundingClientRect().top - scroller.getBoundingClientRect().top - 8;
		placed = scroller.scrollTop;
	};
	place();
	// Charts above size themselves after the first layout and push the panel
	// down: place it again once they settle, unless the user has scrolled.
	for (const delay of [150, 500]) window.setTimeout(() => node.isConnected && Math.abs(scroller.scrollTop - placed) < 2 && place(), delay);
}

function StudentsPanel({ context, result, view }: { context: EvalContext; result: EvalResult; view: StudentsViewLink }) {
	const { toast } = useApp();
	// After a reload or Back: the list as it was left, and the student that was open.
	const [initial] = useState(view.initial);
	const [query, setQuery] = useState(initial?.q ?? "");
	const [filter, setFilter] = useState<StudentFilter>(initial?.filter ?? "");
	const [offset, setOffset] = useState(initial?.offset ?? 0);
	const [rows, setRows] = useState<StudentRow[]>([]);
	const [total, setTotal] = useState(0);
	const [columns, setColumns] = useState<string[]>([]);
	// The student's details in the dialog, as on their checked sheet: with several sets the
	// set column is left out (the set is shown anyway).
	const setColumn = Object.keys(context.config.sets).length > 1 ? context.config.setColumn : null;
	const detailColumns = setColumn ? columns.filter((column) => column !== setColumn) : columns;
	const [sections, setSections] = useState<string[]>([]);
	const [loading, setLoading] = useState(false);
	const [detail, setDetail] = useState<StudentDetail | null>(null);
	const [opening, setOpening] = useState<number | null>(null);
	// The student view last chosen (answers or the checked sheet), kept for the next student and visit.
	const [studentView, setStudentViewState] = useState<StudentView>(readStudentView);
	const setStudentView = (next: StudentView) => {
		setStudentViewState(next);
		try {
			window.localStorage.setItem(STUDENT_VIEW_KEY, next);
		} catch {
			/* storage unavailable */
		}
	};
	const tableRef = useRef<HTMLDivElement>(null);
	const scrollPending = useRef(Boolean(initial));
	const reopenPending = useRef(initial?.student ?? null);
	useEffect(() => view.restored(), [view]);
	useEffect(() => {
		let cancelled = false;
		const timer = window.setTimeout(() => {
			setLoading(true);
			// The URL follows the list, so Back from Results returns to it.
			view.write({ q: query, filter, offset });
			evalStudents(context.dir, { offset, limit: STUDENT_PAGE, q: query, filter })
				.then((response) => {
					if (cancelled) return;
					// A page from an older URL that no longer exists: back to the first page.
					if (offset > 0 && offset >= response.total) {
						setOffset(0);
						return;
					}
					setRows(response.students);
					setTotal(response.total);
					setColumns(response.columns);
					setSections(response.sections);
					if (scrollPending.current) {
						scrollPending.current = false;
						const panel = tableRef.current?.closest<HTMLElement>(".students-panel");
						if (panel) scrollToTop(panel);
					}
				})
				.catch((error) => toast("error", "Students could not be loaded", errorMessage(error)))
				.finally(() => !cancelled && setLoading(false));
		}, query ? 200 : 0);
		return () => {
			cancelled = true;
			window.clearTimeout(timer);
		};
	}, [context.dir, filter, offset, query, result, toast, view]);
	const openDetail = async (index: number) => {
		setOpening(index);
		try {
			setDetail(await evalStudent(context.dir, index));
			view.write({ student: index });
		} catch (error) {
			toast("error", "Student details could not be loaded", errorMessage(error));
			view.write({ student: null });
		} finally {
			setOpening(null);
		}
	};
	useEffect(() => {
		const index = reopenPending.current;
		reopenPending.current = null;
		if (index !== null) void openDetail(index);
	}, []); // eslint-disable-line react-hooks/exhaustive-deps
	const closeDetail = () => {
		setDetail(null);
		view.write({ student: null });
	};
	const changeQuery = (next: string) => {
		setQuery(next);
		setOffset(0);
	};
	const changeFilter = (next: StudentFilter) => {
		setFilter(next);
		setOffset(0);
	};
	const backHref = detail ? href("evaluate", { dir: context.dir, tab: "results", student: detail.index, sq: query, sf: filter, sp: offset || null }) : "";
	const showSections = sections.length > 1;
	return (
		<Panel
			className="students-panel"
			title="Students"
			subtitle={`${formatNumber(total)} shown · ranked by total`}
			actions={
				<div className="row wrap">
					<div className="search-box" style={{ width: 220 }}>
						<MagnifyingGlass size={15} />
						<input className="input" placeholder="Search name, roll or file" value={query} onChange={(event) => changeQuery(event.target.value)} />
					</div>
					{(["", "pass", "fail", "flagged"] as const).map((key) => (
						<button key={key || "all"} type="button" className="chip" aria-pressed={filter === key} onClick={() => changeFilter(key)} disabled={(key === "pass" || key === "fail") && !result.summary.pass.enabled}>
							{key === "" ? "All" : key === "pass" ? "Passed" : key === "fail" ? "Failed" : "Flagged"}
						</button>
					))}
				</div>
			}
			bodyClass=""
		>
			<div className="students-table-wrap" ref={tableRef}>
				<table className="table students-table">
					<thead>
						<tr>
							<th className="num">Rank</th>
							{columns.map((column) => (
								<th key={column}>{column}</th>
							))}
							{result.groupBy && <th className="num">Group rank</th>}
							<th>Set</th>
							{showSections && sections.map((section) => <th key={section} className="num">{section}</th>)}
							<th className="num">Total</th>
							<th className="num">%</th>
							<th className="num">Percentile</th>
							<th>Grade</th>
							{result.summary.pass.enabled && <th>Result</th>}
						</tr>
					</thead>
					<tbody>
						{rows.map((row) => (
							<tr key={row.index} className="clickable-row" onClick={() => openDetail(row.index)}>
								<td className="num strong">{row.rank ?? "-"}</td>
								{columns.map((column) => (
									<td key={column} className="truncate-cell" title={row.values[column]}>
										{row.values[column] || <span className="muted">-</span>}
									</td>
								))}
								{result.groupBy && <td className="num">{row.groupRank ?? "-"}</td>}
								<td>{row.flags.includes("unknown_set") ? <span className="text-warning small" title="Unknown or unkeyed set: not scored">{row.set || "?"} · unknown</span> : row.set || <span className="muted">-</span>}</td>
								{showSections &&
									sections.map((section) => (
										<td key={section} className="num">
											{num(row.sections[section]?.marks, 2)}
										</td>
									))}
								<td className="num strong">
									{opening === row.index ? <Spinner size={12} /> : num(row.total, 2)}
									<span className="muted"> / {num(row.max, 2)}</span>
								</td>
								<td className="num">{num(row.percent, 1)}</td>
								<td className="num">{num(row.percentile, 2)}</td>
								<td>{row.grade ?? "-"}</td>
								{result.summary.pass.enabled && <td>{row.pass === null ? "-" : row.pass ? <span className="badge ok">Pass</span> : <span className="badge error">Fail</span>}</td>}
							</tr>
						))}
					</tbody>
				</table>
				{!rows.length && !loading && <div className="table-more small muted">No students match.</div>}
			</div>
			{total > STUDENT_PAGE && (
				<div className="pager">
					<span className="small muted num">
						{formatNumber(offset + 1)}–{formatNumber(Math.min(total, offset + STUDENT_PAGE))} of {formatNumber(total)}
					</span>
					<IconButton label="Previous page" size="sm" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - STUDENT_PAGE))}>
						<CaretLeft size={14} />
					</IconButton>
					<IconButton label="Next page" size="sm" disabled={offset + STUDENT_PAGE >= total} onClick={() => setOffset(offset + STUDENT_PAGE)}>
						<CaretRight size={14} />
					</IconButton>
				</div>
			)}
			<StudentDialog
				dir={context.dir}
				detail={detail}
				columns={detailColumns}
				rows={rows}
				version={result.last?.evaluatedAt ?? ""}
				view={studentView}
				setView={setStudentView}
				backHref={backHref}
				onClose={closeDetail}
			/>
		</Panel>
	);
}

type StudentView = "answers" | "sheet";
const STUDENT_VIEW_KEY = "crator-eval-student-view";

function readStudentView(): StudentView {
	try {
		return window.localStorage.getItem(STUDENT_VIEW_KEY) === "sheet" ? "sheet" : "answers";
	} catch {
		return "answers";
	}
}

/**
 * A student's details in the order chosen under Student details (Grades & ranking):
 * every column with a value. The first is the student's title, as at the top of their
 * checked sheet and report card.
 */
function studentDetails(student: StudentRow, columns: string[]): Array<{ column: string; value: string }> {
	return columns.map((column) => ({ column, value: (student.values[column] ?? "").trim().replace(/\s+/g, " ") })).filter((item) => item.value);
}

/** The name a student is shown by: the first student detail with a value, else the scan's file name. */
function studentTitle(student: StudentRow, columns: string[]): string {
	return studentDetails(student, columns)[0]?.value ?? student.file;
}

/**
 * One student's answers, or their checked sheet. Links into Results carry
 * `back` (this Evaluate view with the student open) so Results can offer a way
 * back; they do not close the dialog, so Back in the browser lands on the same view.
 */
function StudentDialog({
	dir,
	detail,
	columns,
	rows,
	version,
	view,
	setView,
	backHref,
	onClose,
}: {
	dir: string;
	detail: StudentDetail | null;
	columns: string[];
	rows: StudentRow[];
	version: string;
	view: StudentView;
	setView: (next: StudentView) => void;
	backHref: string;
	onClose: () => void;
}) {
	if (!detail) return null;
	const title = studentTitle(detail, columns);
	// Under the title: the next two student details, then the scan, set and rank.
	const subtitle = studentDetails(detail, columns)
		.slice(1, 3)
		.map((item) => `${item.column} ${item.value}`);
	const back = { href: backHref, label: title };
	const entries = Object.entries(detail.questions);
	const counts = entries.reduce<Record<string, number>>((acc, [, q]) => ((acc[q.v] = (acc[q.v] ?? 0) + 1), acc), {});
	return (
		<Dialog
			open
			onClose={onClose}
			size="wide"
			title={title}
			description={[...subtitle, title !== detail.file ? detail.file : "", detail.set ? `set ${detail.set}` : "", detail.rank ? `rank ${detail.rank}` : "unranked"].filter(Boolean).join(" · ")}
			footer={
				<>
					<a className="btn" href={studentReviewHref(dir, detail.file, undefined, back)}>
						<ArrowSquareOut size={15} /> Open the scan in Results
					</a>
					<Button variant="primary" onClick={onClose} data-autofocus>
						Done
					</Button>
				</>
			}
		>
			<div className="col gap-4">
				{/* Answers: the figures and every answer. Checked sheet: the scan, whose header carries the figures. */}
				<div className="student-view-switch">
					<Segmented
						size="sm"
						value={view}
						onChange={setView}
						ariaLabel="Show"
						options={[
							{ value: "answers", label: "Answers", icon: <ListChecks size={14} /> },
							{ value: "sheet", label: "Checked sheet", icon: <Exam size={14} /> },
						]}
					/>
				</div>
				{detail.flags.length > 0 && <Notice tone="warning">{detail.flags.map((flag) => STUDENT_FLAG_TEXT[flag] ?? flag).join(" · ")}</Notice>}
				{view === "answers" ? (
					<>
						<div className="kpi-grid compact">
							<Kpi label="Total" value={`${num(detail.total, 2)}`} note={`of ${num(detail.max, 2)} · ${num(detail.percent, 1)}%`} tone="accent" />
							<Kpi label="Grade" value={detail.grade ?? "-"} note={detail.pass === null ? undefined : detail.pass ? "Passed" : "Failed"} />
							<Kpi label="Percentile" value={num(detail.percentile, 2)} note={detail.z !== null ? `z ${num(detail.z, 2)}` : undefined} />
							<Kpi label="Answers" value={`${counts.correct ?? 0} ✓`} note={`${counts.wrong ?? 0} wrong · ${counts.blank ?? 0} blank${counts.multi ? ` · ${counts.multi} multiple` : ""}${counts.invalid ? ` · ${counts.invalid} invalid` : ""}`} />
						</div>
						{Object.keys(detail.sections).length > 1 && (
							<div className="student-sections">
								{Object.entries(detail.sections).map(([name, body]) => (
									<div key={name} className="student-section">
										<span className="small strong truncate">{name}</span>
										<span className="num">{num(body.marks, 2)}</span>
										<span className="xsmall muted">
											{body.correct}✓ {body.wrong}✗ {body.blank}○
											{/* Multiple marks and invalid answers have their own counts, so the numbers add up (inspection S1). */}
											{body.multi ? ` ${body.multi} multiple` : ""}
											{body.invalid ? ` ${body.invalid} invalid` : ""}
										</span>
									</div>
								))}
							</div>
						)}
						<div className="verdict-grid" role="list" aria-label="Answers">
							{entries.map(([column, q]) => (
								<a
									key={column}
									role="listitem"
									className={`verdict ${q.v}`}
									href={studentReviewHref(dir, detail.file, column, back)}
									data-tip={`Question ${questionLabel(column)}`}
									data-tip-desc={`Marked ${q.r || "nothing"}, key ${answerText(q.k ?? undefined) || "-"}: ${q.v} (${q.m > 0 ? "+" : ""}${q.m}). Click to open the scan at this question.`}
								>
									<span className="verdict-q num">{questionLabel(column)}</span>
									<span className="verdict-r">{q.r || "–"}</span>
								</a>
							))}
						</div>
						<p className="xsmall muted">Click a question to open the scan zoomed to that bubble.</p>
					</>
				) : (
					<CheckedSheetView dir={dir} detail={detail} title={title} columns={columns} rows={rows} version={version} />
				)}
			</div>
		</Dialog>
	);
}

/**
 * What the boxes on a checked sheet mean (colours: src/scoring/checked_sheets.py RGB):
 * green every option of the right answer (filled: the student marked it; empty: they
 * missed it), red a mark that is not part of it, grey a mark on a question that is not
 * scored (only when the sheet has one).
 */
const CHECKED_LEGEND: Array<{ tone: string; label: string }> = [
	{ tone: "right", label: "Correct answer" },
	{ tone: "wrong", label: "Wrong mark" },
];
const NOT_SCORED_VERDICTS = new Set(["bonus", "dropped", "ignored"]);

/**
 * The student's checked sheet: their scan with the marking drawn on it, drawn
 * by the agent from the last grading (whether or not grading wrote the
 * folder), with zoom and pan, full screen (← → browse the students of this
 * page) and a copy to save.
 */
function CheckedSheetView({ dir, detail, title, columns, rows, version }: { dir: string; detail: StudentDetail; title: string; columns: string[]; rows: StudentRow[]; version: string }) {
	const absent = detail.flags.includes("absent");
	const [image, setImage] = useState<{ index: number; src: string | null; error: string | null }>({ index: detail.index, src: null, error: null });
	const [fullScreen, setFullScreen] = useState<number | null>(null);
	useEffect(() => {
		if (absent) return;
		const controller = new AbortController();
		let objectUrl: string | null = null;
		setImage({ index: detail.index, src: null, error: null });
		fetchCheckedSheet(dir, detail.index, version, controller.signal)
			.then((blob) => {
				objectUrl = URL.createObjectURL(blob);
				setImage({ index: detail.index, src: objectUrl, error: null });
			})
			.catch((error) => {
				if (!controller.signal.aborted) setImage({ index: detail.index, src: null, error: errorMessage(error) });
			});
		return () => {
			controller.abort();
			if (objectUrl) URL.revokeObjectURL(objectUrl);
		};
	}, [absent, detail.index, dir, version]);
	// Full screen browses the students of this page that have a sheet to show.
	const items = useMemo(() => {
		const list = rows.filter((row) => !row.flags.includes("absent"));
		const source = list.some((row) => row.index === detail.index) ? list : [detail as StudentRow, ...list];
		return source.map((row) => ({ id: String(row.index), src: checkedSheetUrl(dir, row.index, version), title: studentTitle(row, columns), row }));
	}, [columns, detail, dir, rows, version]);
	const current = Math.max(0, items.findIndex((item) => item.row.index === detail.index));
	const unavailable = absent || Boolean(image.error);
	// Only what the sheet shows, as its own legend: grey boxes for a mark on a bonus, dropped or
	// ignored question; no green or red on a sheet that is not scored (blank or unknown set).
	const notScored = Object.values(detail.questions).some((q) => NOT_SCORED_VERDICTS.has(q.v) && Boolean(q.r));
	const scored = Boolean(detail.set) && !detail.flags.includes("unknown_set");
	const legend = [...(scored ? CHECKED_LEGEND : []), ...(notScored ? [{ tone: "neutral", label: "Not scored" }] : [])];
	return (
		<div className="checked-sheet">
			<div className="checked-sheet-bar">
				<ul className="checked-legend" aria-label="What the boxes mean">
					{legend.map((item) => (
						<li key={item.tone}>
							<span className={`checked-swatch ${item.tone}`} aria-hidden />
							{item.label}
						</li>
					))}
				</ul>
				<div className="row" style={{ gap: 6 }}>
					<Button size="sm" variant="ghost" icon={<CornersOut size={14} />} onClick={() => setFullScreen(current)} disabled={unavailable}>
						Full screen
					</Button>
					{unavailable ? (
						<Button size="sm" variant="ghost" icon={<DownloadSimple size={14} />} disabled>
							Save image
						</Button>
					) : (
						<a className="btn sm ghost" href={checkedSheetUrl(dir, detail.index, version, true)} download>
							<DownloadSimple size={14} /> Save image
						</a>
					)}
				</div>
			</div>
			<div className={`checked-sheet-frame ${detail.flags.length > 0 ? "with-notice" : ""}`}>
				{absent ? (
					<EmptyState icon={<Exam size={26} />} title="No checked sheet">
						This sheet could not be read (its corner markers were not found), so there is nothing to mark on it.
					</EmptyState>
				) : image.error ? (
					<EmptyState icon={<Exam size={26} />} title="The checked sheet could not be drawn">
						{image.error}
					</EmptyState>
				) : image.src && image.index === detail.index ? (
					<ZoomableImage key={image.src} src={image.src} alt={`Checked sheet of ${title}`} className="checked-sheet-image" />
				) : (
					<div className="zoom-loading" aria-live="polite">
						<Spinner size={20} />
						<span className="small muted">Drawing the checked sheet</span>
					</div>
				)}
			</div>
			<p className="xsmall muted">Drawn from the last grading: beside each question, a tick or cross and the marks it earned. Scroll to zoom, drag to move, double-click for 100%.</p>
			{fullScreen !== null && items.length > 0 && (
				<ImageLightbox
					items={items}
					index={fullScreen}
					onIndexChange={setFullScreen}
					onClose={() => setFullScreen(null)}
					details={(item) => (
						<span className="xsmall muted">
							{[item.row.rank ? `Rank ${item.row.rank}` : "Not ranked", `${num(item.row.total, 2)} of ${num(item.row.max, 2)}`, item.title !== item.row.file ? item.row.file : ""].filter(Boolean).join(" · ")}
						</span>
					)}
					actions={(item) => (
						<a className="btn sm ghost" href={checkedSheetUrl(dir, item.row.index, version, true)} download>
							<DownloadSimple size={14} /> Save image
						</a>
					)}
				/>
			)}
		</div>
	);
}
