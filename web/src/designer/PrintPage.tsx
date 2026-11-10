import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
	CaretDoubleLeft,
	CaretDoubleRight,
	CaretLeft,
	CaretRight,
	Check,
	CheckCircle,
	FileArrowUp,
	FilePdf,
	FileText,
	FolderOpen,
	PenNib,
	Printer,
	Trash,
	Warning,
	WarningCircle,
	X,
} from "@phosphor-icons/react";
import { ApiError, errorMessage } from "../api/http";
import { openPrinted, planPrint, printDataRow, printPreviewPng, startPrint, uploadPrintData, type Design, type PrintData, type PrintPlan, type PrintRequest, type PrintResult, type SerialOverride } from "../api/design";
import { cancelJob, getJobPatiently, getTemplate, pickFolder, type Job, type TemplateSummary } from "../api/platform";
import { navigate } from "../lib/router";
import { sayFolderWindowOpen } from "../lib/folderWindow";
import { GuideLink } from "../guide/GuideLink";
import { formatNumber, middleTruncate, useApp } from "../lib/store";
import { Button, DefaultsButton, EmptyState, IconButton, Notice, NumberStepper, PathPicker, ProgressBar, Segmented, Spinner, useElementSize } from "../ui";
import { useRestoreDefaults } from "../components/defaults";
import { pageSize, serialText } from "./model";

type Mode = "blank" | "list";

/** One sheet (blank mode) and one copy per row (list mode) until changed. */
const DEFAULT_COUNT = 1;

function defaultFileName(name: string): string {
	const now = new Date();
	const pad = (value: number) => String(value).padStart(2, "0");
	return `${name} ${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())} ${pad(now.getHours())}${pad(now.getMinutes())}`.replace(/[<>:"/\\|?*]+/g, "-");
}

export function PrintPage({ templateId }: { templateId: string }) {
	const [template, setTemplate] = useState<{ summary: TemplateSummary; design: Design | null } | null>(null);
	const [loadError, setLoadError] = useState<string | null>(null);

	useEffect(() => {
		let cancelled = false;
		getTemplate(templateId)
			.then((response) => {
				if (cancelled) return;
				const design = (response.document.crator?.design as Design | undefined) ?? null;
				setTemplate({ summary: response.summary, design });
			})
			.catch((error) => !cancelled && setLoadError(errorMessage(error, "The template could not be opened.")));
		return () => {
			cancelled = true;
		};
	}, [templateId]);

	if (loadError) {
		return (
			<div className="page">
				<div className="page-inner narrow">
					<Notice tone="error" title="Template could not be opened" action={<Button size="sm" onClick={() => navigate("templates")}>Back to templates</Button>}>
						{loadError}
					</Notice>
				</div>
			</div>
		);
	}
	if (!template) {
		return (
			<div className="page full">
				<div className="topbar">
					<div className="skeleton" style={{ width: 240, height: 22 }} />
				</div>
				<div className="pr-layout">
					<div className="pr-settings">
						<div className="skeleton" style={{ height: 180 }} />
						<div className="skeleton" style={{ height: 120 }} />
					</div>
					<div className="pr-preview">
						<div className="skeleton pr-skeleton-page" />
					</div>
				</div>
			</div>
		);
	}
	if (!template.design) {
		return (
			<div className="page">
				<div className="page-inner narrow">
					<EmptyState
						icon={<Printer size={22} />}
						title="This template has no printable artwork"
						actions={
							<>
								<Button onClick={() => navigate("templates")}>Back to templates</Button>
								<Button variant="primary" icon={<PenNib size={15} />} onClick={() => navigate("templates/design")}>
									Design a new template
								</Button>
							</>
						}
					>
						“{template.summary.name}” was drawn on a scanned sheet, so CRATOR has nothing to print for it. Print your original sheet, or design a printable one in the Designer.
					</EmptyState>
				</div>
			</div>
		);
	}
	return <PrintWorkspace templateId={templateId} summary={template.summary} design={template.design} />;
}

// ------------------------------------------------------------------ workspace

function PrintWorkspace({ templateId, summary, design }: { templateId: string; summary: TemplateSummary; design: Design }) {
	const { toast } = useApp();
	const [mode, setMode] = useState<Mode>("blank");
	const [blankCount, setBlankCount] = useState(DEFAULT_COUNT);
	const [copies, setCopies] = useState(DEFAULT_COUNT);
	const [data, setData] = useState<PrintData | null>(null);
	const [dataBusy, setDataBusy] = useState(false);
	const [dataError, setDataError] = useState<string | null>(null);
	const [dragging, setDragging] = useState(false);
	const [serialEdits, setSerialEdits] = useState<SerialOverride>({});
	const [plan, setPlan] = useState<PrintPlan | null>(null);
	const [planError, setPlanError] = useState<string | null>(null);
	const [planLoading, setPlanLoading] = useState(true);
	const [pageIndex, setPageIndex] = useState(0);
	const [pageDraft, setPageDraft] = useState("1");
	const [preview, setPreview] = useState<{ url: string; key: string } | null>(null);
	const [previewLoading, setPreviewLoading] = useState(false);
	const [previewError, setPreviewError] = useState<string | null>(null);
	const [outputDir, setOutputDir] = useState<string | null>(null);
	const [picking, setPicking] = useState(false);
	const [fileName, setFileName] = useState(() => defaultFileName(summary.name));
	const [fileNameEdited, setFileNameEdited] = useState(false);
	const [job, setJob] = useState<Job | null>(null);
	const [jobError, setJobError] = useState<string | null>(null);
	const fileRef = useRef<HTMLInputElement>(null);
	const mounted = useRef(true);
	const [frameRef, frame] = useElementSize<HTMLDivElement>();

	useEffect(() => {
		mounted.current = true;
		return () => {
			mounted.current = false;
		};
	}, []);

	const sheet = useMemo(() => pageSize({ page: design.page ?? { size: "A4", orientation: "portrait", margin: 6 }, markers: design.markers, theme: design.theme, elements: [] } as Design, null), [design]);

	const request: PrintRequest = useMemo(
		() => ({
			templateId,
			dataId: mode === "list" ? data?.dataId ?? null : null,
			copies: mode === "list" ? copies : blankCount,
			serial: Object.keys(serialEdits).length ? serialEdits : null,
		}),
		[templateId, mode, data, copies, blankCount, serialEdits],
	);
	const requestKey = JSON.stringify(request);

	// ------------------------------------------------------------- plan

	useEffect(() => {
		let cancelled = false;
		setPlanLoading(true);
		const timer = window.setTimeout(() => {
			planPrint(request)
				.then((result) => {
					if (cancelled) return;
					setPlan(result);
					setPlanError(null);
				})
				.catch((error) => !cancelled && setPlanError(errorMessage(error, "The print run could not be checked.")))
				.finally(() => !cancelled && setPlanLoading(false));
		}, 250);
		return () => {
			cancelled = true;
			window.clearTimeout(timer);
		};
	}, [requestKey]); // eslint-disable-line react-hooks/exhaustive-deps

	const pages = plan?.pages ?? 0;
	useEffect(() => {
		if (pages && pageIndex > pages - 1) setPageIndex(pages - 1);
	}, [pages, pageIndex]);
	useEffect(() => setPageDraft(String(pageIndex + 1)), [pageIndex]);

	// ------------------------------------------------------------- preview

	const aspect = sheet.width / sheet.height;
	const paperW = frame.width && frame.height ? Math.floor(Math.min(frame.width, frame.height * aspect)) : 0;
	const paperH = Math.floor(paperW / aspect);
	const previewWidth = Math.max(400, Math.min(2000, Math.ceil(((paperW || 600) * (window.devicePixelRatio || 1)) / 200) * 200));
	const previewKey = `${requestKey}|${mode}|${pageIndex}|${previewWidth}`;
	useEffect(() => {
		if (!frame.width) return;
		const controller = new AbortController();
		const timer = window.setTimeout(() => {
			setPreviewLoading(true);
			// Blank sheets preview exactly as they print; a list not uploaded yet shows sample values.
			const body: PrintRequest & { page: number; width: number; blank: boolean } = { ...request, page: pageIndex, width: previewWidth, blank: mode === "blank" };
			printPreviewPng(body, controller.signal)
				.then((blob) => {
					const url = URL.createObjectURL(blob);
					setPreview((previous) => {
						if (previous) URL.revokeObjectURL(previous.url);
						return { url, key: previewKey };
					});
					setPreviewError(null);
				})
				.catch((error) => {
					if (controller.signal.aborted) return;
					setPreviewError(errorMessage(error, "The page preview could not be rendered."));
				})
				.finally(() => !controller.signal.aborted && setPreviewLoading(false));
		}, 180);
		return () => {
			window.clearTimeout(timer);
			controller.abort();
		};
	}, [previewKey, frame.width]); // eslint-disable-line react-hooks/exhaustive-deps

	useEffect(() => () => setPreview((previous) => (previous && URL.revokeObjectURL(previous.url), null)), []);

	useEffect(() => {
		const onKey = (event: KeyboardEvent) => {
			const target = event.target as HTMLElement;
			if (target.closest("input, textarea, select") || document.querySelector(".dialog-backdrop")) return;
			if (event.key === "ArrowRight" || event.key === "PageDown") setPageIndex((value) => Math.min(Math.max(0, pages - 1), value + 1));
			if (event.key === "ArrowLeft" || event.key === "PageUp") setPageIndex((value) => Math.max(0, value - 1));
			if (event.key === "Home") setPageIndex(0);
			if (event.key === "End") setPageIndex(Math.max(0, pages - 1));
		};
		window.addEventListener("keydown", onKey);
		return () => window.removeEventListener("keydown", onKey);
	}, [pages]);

	// ------------------------------------------------------------- data

	const upload = async (file: File | undefined) => {
		if (!file) return;
		setDataBusy(true);
		setDataError(null);
		try {
			const response = await uploadPrintData(file);
			setData(response);
			setPageIndex(0);
		} catch (error) {
			setDataError(errorMessage(error, "The list could not be read."));
		} finally {
			setDataBusy(false);
			if (fileRef.current) fileRef.current.value = "";
		}
	};

	// ------------------------------------------------------------- serials

	const serialSources = (plan?.serialSources ?? []).filter((item) => item.prefix !== undefined);
	const firstSerial = serialSources[0];
	const serial = firstSerial
		? {
				prefix: serialEdits.prefix ?? firstSerial.prefix ?? "",
				start: serialEdits.start ?? firstSerial.start ?? 1,
				digits: serialEdits.digits ?? firstSerial.digits ?? 6,
				step: serialEdits.step ?? firstSerial.step ?? 1,
			}
		: null;

	// ------------------------------------------------------------- job

	const running = job !== null && (job.state === "running" || job.state === "queued");
	const result = job?.state === "done" ? (job.result as PrintResult | null) : null;
	const planErrors = (plan?.warnings ?? []).filter((item) => item.level === "error");
	const planWarnings = (plan?.warnings ?? []).filter((item) => item.level === "warning");
	const needsList = mode === "list" && !data;
	const canGenerate = !running && !planLoading && !planError && !planErrors.length && pages > 0 && !needsList;

	const generate = useCallback(async () => {
		setJobError(null);
		setJob(null);
		try {
			let current = await startPrint({ ...request, outputDir, fileName: fileName.trim() || null });
			setJob(current);
			while (mounted.current && (current.state === "running" || current.state === "queued")) {
				await new Promise((resolve) => window.setTimeout(resolve, 450));
				current = await getJobPatiently(current.id); // rides out a moment without an answer (inspection W3)
				if (mounted.current) setJob(current);
			}
			if (!mounted.current) return;
			if (current.state === "done") {
				const printed = current.result as PrintResult | null;
				if (printed?.cancelled) setJob({ ...current, state: "cancelled" });
				else {
					toast("success", "PDF ready", `${formatNumber(printed?.pages ?? 0)} pages`);
					if (!fileNameEdited) setFileName(defaultFileName(summary.name));
				}
			} else if (current.state === "error") setJobError(current.error || "The PDF could not be written.");
		} catch (error) {
			if (mounted.current) {
				// Generate is usable again: a lost job must not leave "Page N of M" on screen (inspection W3).
				setJob(null);
				setJobError(errorMessage(error, "Printing could not start."));
			}
		}
	}, [request, outputDir, fileName, fileNameEdited, summary.name, toast]);

	const cancel = async () => {
		if (!job) return;
		try {
			setJob(await cancelJob(job.id));
		} catch (error) {
			toast("error", "Could not cancel", errorMessage(error));
		}
	};

	const open = async (folder: boolean) => {
		if (!result?.path) return;
		try {
			await openPrinted(result.path, folder);
		} catch (error) {
			toast("error", folder ? "Could not open the folder" : "Could not open the PDF", errorMessage(error));
		}
	};

	const chooseFolder = async () => {
		setPicking(true);
		try {
			const response = await pickFolder("Choose where to save the PDF");
			if (response.path) setOutputDir(response.path);
		} catch (error) {
			if (sayFolderWindowOpen(error, toast)) return;
			if (!(error instanceof ApiError && error.status === 400)) toast("error", "Could not choose a folder", errorMessage(error));
		} finally {
			setPicking(false);
		}
	};

	// Rows beyond the uploaded sample are fetched on demand for the preview caption.
	const [fetchedRow, setFetchedRow] = useState<{ index: number; row: Record<string, string> } | null>(null);
	const previewRow = mode === "list" && data ? Math.floor(pageIndex / Math.max(1, copies)) : -1;
	useEffect(() => {
		if (!data || previewRow < data.sample.length || previewRow >= data.count || fetchedRow?.index === previewRow) return;
		let cancelled = false;
		printDataRow(data.dataId, previewRow)
			.then((response) => !cancelled && setFetchedRow(response))
			.catch(() => undefined);
		return () => {
			cancelled = true;
		};
	}, [data, previewRow]); // eslint-disable-line react-hooks/exhaustive-deps

	// ------------------------------------------------------------- render

	const rowInfo = (() => {
		if (mode !== "list" || !data || !pages) return null;
		const row = Math.floor(pageIndex / Math.max(1, copies));
		const copy = (pageIndex % Math.max(1, copies)) + 1;
		const sample = data.sample[row] ?? (fetchedRow?.index === row ? fetchedRow.row : undefined);
		const used = (plan?.columnsUsed ?? []).filter((column) => sample && Object.keys(sample).some((key) => key.toLowerCase() === column.toLowerCase()));
		const values = sample
			? (used.length ? used : data.columns.slice(0, 2))
					.map((column) => {
						const key = Object.keys(sample).find((item) => item.toLowerCase() === column.toLowerCase()) ?? column;
						return `${key} ${sample[key] ?? ""}`.trim();
					})
					.join(" · ")
			: "";
		return { row: row + 1, copy, values };
	})();

	// "Use defaults": the count shown for the current mode, and the serial numbers as the design sets them.
	const restoreDefaults = useRestoreDefaults();
	const countIsDefault = mode === "blank" ? blankCount === DEFAULT_COUNT : copies === DEFAULT_COUNT;
	const restoreCount = () => {
		if (mode === "blank") {
			const previous = blankCount;
			restoreDefaults(
				() => setBlankCount(DEFAULT_COUNT),
				() => setBlankCount(previous),
			);
		} else {
			const previous = copies;
			restoreDefaults(
				() => setCopies(DEFAULT_COUNT),
				() => setCopies(previous),
			);
		}
	};
	const restoreSerial = () => {
		const previous = serialEdits;
		restoreDefaults(
			() => setSerialEdits({}),
			() => setSerialEdits(previous),
		);
	};

	const columnsUsed = plan?.columnsUsed ?? [];
	const hasColumn = (column: string) => Boolean(data?.columns.some((item) => item.toLowerCase() === column.toLowerCase()));
	const showSkeleton = !preview;

	return (
		<div className="page full pr-root">
			<header className="topbar">
				<div className="topbar-title" style={{ alignItems: "center" }}>
					<IconButton label="Back to templates" tipSide="bottom" onClick={() => navigate("templates")}>
						<CaretLeft size={16} />
					</IconButton>
					<h1>Print sheets</h1>
					<span className="crumb truncate" title={summary.name}>
						{summary.name}
					</span>
					<GuideLink id="printing" title="Printing" newTab />
				</div>
				<div className="topbar-actions">
					<Button size="sm" icon={<PenNib size={15} />} onClick={() => navigate(`templates/design/${templateId}`)}>
						Edit design
					</Button>
				</div>
			</header>
			<div className="pr-layout">
				<div className="pr-settings">
					<section className="pr-section">
						<div className="pr-section-head">
							<h2>What to print</h2>
							<DefaultsButton onClick={restoreCount} isDefault={countIsDefault} what={mode === "blank" ? "the number of sheets" : "the copies of each sheet"} />
						</div>
						<Segmented
							value={mode}
							onChange={(next) => {
								setMode(next);
								setPageIndex(0);
							}}
							ariaLabel="Data source"
							options={[
								{ value: "blank", label: "Blank sheets", icon: <FileText size={15} /> },
								{ value: "list", label: "From a list", icon: <FileArrowUp size={15} /> },
							]}
						/>
						{mode === "blank" ? (
							<div className="col gap-3">
								<p className="pr-help">Identical sheets, each with its own serial number and page number where the design asks for one.</p>
								<div className="pr-field-row">
									<label className="field-label" htmlFor="pr-count">
										Number of sheets
									</label>
									<NumberStepper value={blankCount} onChange={setBlankCount} min={1} max={100000} ariaLabel="Number of sheets" />
								</div>
								<div className="preset-row">
									{[10, 50, 100, 500, 1000].map((value) => (
										<button key={value} type="button" className="chip" aria-pressed={blankCount === value} onClick={() => setBlankCount(value)}>
											{formatNumber(value)}
										</button>
									))}
								</div>
							</div>
						) : (
							<div className="col gap-3">
								<p className="pr-help">One sheet per row. Barcodes, QR codes, pre-filled grids and text placeholders read the matching columns.</p>
								<input ref={fileRef} type="file" hidden accept=".csv,.xlsx,.xlsm,.txt,.tsv" onChange={(event) => void upload(event.target.files?.[0])} />
								{data ? (
									<div className="pr-file">
										<span className="pr-file-icon">
											<FileText size={20} />
										</span>
										<div className="col grow" style={{ gap: 0 }}>
											<strong className="truncate" title={data.filename}>
												{data.filename}
											</strong>
											<span className="xsmall muted">
												{formatNumber(data.count)} row{data.count === 1 ? "" : "s"} · {data.columns.length} column{data.columns.length === 1 ? "" : "s"}
											</span>
										</div>
										<Button size="sm" onClick={() => fileRef.current?.click()} loading={dataBusy}>
											Replace
										</Button>
										<IconButton
											label="Remove list"
											size="sm"
											onClick={() => {
												setData(null);
												setDataError(null);
												setPageIndex(0);
											}}
										>
											<Trash size={14} />
										</IconButton>
									</div>
								) : (
									<div
										className={`pr-drop ${dragging ? "dragging" : ""}`}
										onDragOver={(event) => {
											event.preventDefault();
											setDragging(true);
										}}
										onDragLeave={() => setDragging(false)}
										onDrop={(event) => {
											event.preventDefault();
											setDragging(false);
											void upload(event.dataTransfer.files?.[0]);
										}}
									>
										{dataBusy ? <Spinner size={20} /> : <FileArrowUp size={24} />}
										<div className="col" style={{ gap: 2, alignItems: "center" }}>
											<strong>Drop a CSV or Excel file</strong>
											<span className="xsmall muted">First row = column names, e.g. Roll, Name</span>
										</div>
										<Button size="sm" onClick={() => fileRef.current?.click()} disabled={dataBusy}>
											Choose file
										</Button>
									</div>
								)}
								{dataError && <Notice tone="error">{dataError}</Notice>}
								{columnsUsed.length > 0 && (
									<div className="pr-columns">
										<span className="xsmall muted">This design reads</span>
										<div className="chip-row">
											{columnsUsed.map((column) => {
												const present = data ? hasColumn(column) : null;
												return (
													<span key={column} className={`pr-col ${present === null ? "" : present ? "ok" : "missing"}`} title={present === null ? "Upload a list to check" : present ? "Found in the list" : "Not in the list"}>
														{present === null ? null : present ? <Check size={12} weight="bold" /> : <X size={12} weight="bold" />}
														<span className="mono">{column}</span>
													</span>
												);
											})}
										</div>
									</div>
								)}
								{data && data.sample.length > 0 && (
									<div className="table-wrap pr-sample">
										<table className="table">
											<thead>
												<tr>
													<th className="num">#</th>
													{data.columns.map((column) => (
														<th key={column} className={columnsUsed.some((used) => used.toLowerCase() === column.toLowerCase()) ? "used" : undefined}>
															{column}
														</th>
													))}
												</tr>
											</thead>
											<tbody>
												{data.sample.slice(0, 5).map((row, index) => (
													<tr key={index}>
														<td className="num muted">{index + 1}</td>
														{data.columns.map((column) => (
															<td key={column} className="mono">
																{row[column]}
															</td>
														))}
													</tr>
												))}
											</tbody>
										</table>
										{data.count > 5 && <div className="pr-sample-more xsmall muted">+ {formatNumber(data.count - 5)} more rows</div>}
									</div>
								)}
								<div className="pr-field-row">
									<label className="field-label">Copies of each sheet</label>
									<NumberStepper value={copies} onChange={setCopies} min={1} max={100} ariaLabel="Copies per row" />
								</div>
							</div>
						)}
					</section>

					{serial && firstSerial && (
						<section className="pr-section">
							<div className="pr-section-head">
								<h2>Serial numbers</h2>
								{/* The defaults are the serial settings saved in the design (replaces the former Reset). */}
								<DefaultsButton onClick={restoreSerial} isDefault={Object.keys(serialEdits).length === 0} what="the serial numbers (as set in the design)" />
							</div>
							<p className="pr-help">
								Used by {serialSources.map((item) => `${item.type === "qr" ? "QR" : "barcode"} “${item.name}”`).join(", ")}. Each page gets the next number.
								{serialSources.length > 1 ? ` The boxes show the settings of “${firstSerial.name}”; a value you change here applies to all ${serialSources.length} serial codes.` : ""}
							</p>
							<div className="pr-serial-grid">
								<label className="field">
									<span className="field-label">Prefix</span>
									<input className="input sm mono" value={serial.prefix} maxLength={24} onChange={(event) => setSerialEdits((current) => ({ ...current, prefix: event.target.value }))} />
								</label>
								<label className="field">
									<span className="field-label">Start</span>
									<NumberStepper value={serial.start} onChange={(start) => setSerialEdits((current) => ({ ...current, start }))} min={0} max={999999999} ariaLabel="Serial start" />
								</label>
								<label className="field">
									<span className="field-label">Digits</span>
									<NumberStepper value={serial.digits} onChange={(digits) => setSerialEdits((current) => ({ ...current, digits }))} min={1} max={30} ariaLabel="Serial digits" />
								</label>
								<label className="field">
									<span className="field-label">Step</span>
									<NumberStepper value={serial.step} onChange={(step) => setSerialEdits((current) => ({ ...current, step }))} min={1} max={1000} ariaLabel="Serial step" />
								</label>
							</div>
							<p className="pr-example">
								First <span className="mono">{serialText(serial, 0)}</span>
								{pages > 1 && (
									<>
										<span className="muted"> · </span>Last <span className="mono">{serialText(serial, pages - 1)}</span>
									</>
								)}
							</p>
						</section>
					)}

					<section className="pr-section">
						<div className="pr-section-head">
							<h2>Check</h2>
							{planLoading && <Spinner size={14} />}
						</div>
						<div className="pr-summary">
							<div className="pr-pages">
								<span className="num">{formatNumber(pages)}</span>
								<span>page{pages === 1 ? "" : "s"}</span>
							</div>
							<span className="xsmall muted">
								{mode === "list" && data ? `${formatNumber(data.count)} rows × ${copies} cop${copies === 1 ? "y" : "ies"}` : mode === "blank" ? `${formatNumber(blankCount)} blank sheet${blankCount === 1 ? "" : "s"}` : "Upload a list to count pages"}
							</span>
						</div>
						{planError && <Notice tone="error">{planError}</Notice>}
						{!planError && plan && !planErrors.length && !planWarnings.length && !needsList && (
							<p className="pr-ok">
								<CheckCircle size={16} weight="fill" /> No problems found.
							</p>
						)}
						{(planErrors.length > 0 || planWarnings.length > 0) && (
							<ul className="pr-issues">
								{[...planErrors, ...planWarnings].map((item, index) => (
									<li key={index} className={item.level}>
										{item.level === "error" ? <WarningCircle size={15} weight="fill" /> : <Warning size={15} weight="fill" />}
										<div className="col" style={{ gap: 2 }}>
											<span>{item.message}</span>
											{item.rows.length > 0 && (
												<span className="xsmall muted">
													Row{item.rows.length === 1 ? "" : "s"} {item.rows.slice(0, 8).join(", ")}
													{item.count > 8 ? " …" : ""}
												</span>
											)}
										</div>
									</li>
								))}
							</ul>
						)}
					</section>

					<section className="pr-section">
						<div className="pr-section-head">
							<h2>Save to</h2>
						</div>
						<PathPicker value={outputDir} placeholder="Downloads › CRATOR-Print" onPick={() => void chooseFolder()} onClear={() => setOutputDir(null)} buttonLabel="Change" loading={picking} disabled={running} />
						<label className="field">
							<span className="field-label">File name</span>
							<div className="pr-filename">
								<input
									className="input sm"
									value={fileName}
									maxLength={100}
									disabled={running}
									onChange={(event) => {
										setFileName(event.target.value);
										setFileNameEdited(true);
									}}
									aria-label="File name"
								/>
								<span className="muted small">.pdf</span>
							</div>
						</label>
					</section>

					<div className="pr-footer">
						{running && job ? (
							<div className="col gap-3">
								<div className="row between">
									<strong className="small">
										{job.progress.total ? `Page ${formatNumber(job.progress.done)} of ${formatNumber(job.progress.total)}` : "Starting…"}
									</strong>
									<Button size="sm" variant="ghost" onClick={() => void cancel()}>
										Cancel
									</Button>
								</div>
								<ProgressBar value={job.progress.done} max={job.progress.total || 1} indeterminate={!job.progress.total} label="Print progress" />
							</div>
						) : result ? (
							<div className="pr-done">
								<div className="row" style={{ gap: 10 }}>
									<span className="pr-done-icon">
										<FilePdf size={20} weight="fill" />
									</span>
									<div className="col grow" style={{ gap: 0 }}>
										<strong>PDF ready</strong>
										<span className="xsmall muted">
											{formatNumber(result.pages)} pages in {result.seconds < 10 ? result.seconds.toFixed(1) : Math.round(result.seconds)} s
										</span>
									</div>
									<IconButton label="Dismiss" size="sm" onClick={() => setJob(null)}>
										<X size={13} />
									</IconButton>
								</div>
								<span className="pr-done-path mono xsmall" title={result.path}>
									{middleTruncate(result.path, 64)}
								</span>
								{result.problems?.length > 0 && (
									<Notice tone="warning" title={`${result.problems.length} page${result.problems.length === 1 ? "" : "s"} printed with a problem`}>
										{result.problems.slice(0, 3).map((problem) => `Page ${problem.page}: ${problem.message}`).join(" · ")}
									</Notice>
								)}
								<div className="row">
									<Button size="sm" variant="primary" icon={<FilePdf size={14} />} onClick={() => void open(false)}>
										Open PDF
									</Button>
									<Button size="sm" icon={<FolderOpen size={14} />} onClick={() => void open(true)}>
										Open folder
									</Button>
									<Button size="sm" variant="ghost" onClick={() => void generate()} disabled={!canGenerate}>
										Print again
									</Button>
								</div>
							</div>
						) : (
							<div className="col gap-3">
								{job?.state === "cancelled" && <Notice tone="info">Printing was cancelled. No file was written.</Notice>}
								{jobError && <Notice tone="error" title="The PDF was not created">{jobError}</Notice>}
								<Button variant="primary" size="lg" block icon={<Printer size={17} />} onClick={() => void generate()} disabled={!canGenerate}>
									{pages ? `Generate PDF · ${formatNumber(pages)} page${pages === 1 ? "" : "s"}` : "Generate PDF"}
								</Button>
								{needsList && <span className="xsmall muted pr-center">Upload a list first, or switch to blank sheets.</span>}
								{!needsList && planErrors.length > 0 && <span className="xsmall pr-center pr-error-text">Fix the problems above to print.</span>}
							</div>
						)}
					</div>
				</div>

				<div className="pr-preview">
					<div className="pr-preview-frame" ref={frameRef}>
						<div className="pr-paper" style={{ width: paperW, height: paperH }}>
							{preview && <img src={preview.url} alt={`Page ${pageIndex + 1} preview`} className={previewLoading ? "loading" : ""} draggable={false} />}
							{showSkeleton && !previewError && <div className="skeleton pr-paper-skeleton" />}
							{previewLoading && preview && (
								<span className="pr-preview-spinner">
									<Spinner size={14} />
								</span>
							)}
							{previewError && (
								<div className="pr-preview-error">
									<WarningCircle size={22} />
									<span className="small">{previewError}</span>
								</div>
							)}
						</div>
					</div>
					<div className="pr-pager">
						<IconButton label="First page (Home)" size="sm" onClick={() => setPageIndex(0)} disabled={pageIndex === 0}>
							<CaretDoubleLeft size={14} />
						</IconButton>
						<IconButton label="Previous page (←)" size="sm" onClick={() => setPageIndex((value) => Math.max(0, value - 1))} disabled={pageIndex === 0}>
							<CaretLeft size={14} />
						</IconButton>
						<span className="pr-page-label">
							Page
							<input
								className="input sm num pr-page-input"
								value={pageDraft}
								inputMode="numeric"
								aria-label="Page number"
								onChange={(event) => setPageDraft(event.target.value)}
								onBlur={() => {
									const value = parseInt(pageDraft, 10);
									if (Number.isFinite(value)) setPageIndex(Math.min(Math.max(0, pages - 1), Math.max(0, value - 1)));
									else setPageDraft(String(pageIndex + 1));
								}}
								onKeyDown={(event) => event.key === "Enter" && (event.target as HTMLInputElement).blur()}
								style={{ width: `${Math.max(3, String(pages).length + 1)}ch` }}
							/>
							of <span className="num">{formatNumber(Math.max(pages, 1))}</span>
						</span>
						<IconButton label="Next page (→)" size="sm" onClick={() => setPageIndex((value) => Math.min(Math.max(0, pages - 1), value + 1))} disabled={pageIndex >= pages - 1}>
							<CaretRight size={14} />
						</IconButton>
						<IconButton label="Last page (End)" size="sm" onClick={() => setPageIndex(Math.max(0, pages - 1))} disabled={pageIndex >= pages - 1}>
							<CaretDoubleRight size={14} />
						</IconButton>
					</div>
					<p className="pr-row-info xsmall muted">
						{rowInfo ? (
							<>
								Row {formatNumber(rowInfo.row)}
								{copies > 1 ? ` · copy ${rowInfo.copy} of ${copies}` : ""}
								{rowInfo.values ? <span className="mono"> · {rowInfo.values}</span> : null}
							</>
						) : needsList ? (
							"Sample values show where the list's data will print. Upload a list to see each page."
						) : (
							"Exactly as it will print, including serial numbers and page numbers."
						)}
					</p>
				</div>
			</div>
		</div>
	);
}
