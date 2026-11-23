import { useEffect, useMemo, useRef, useState } from "react";
import { ArrowDown, ArrowLeft, ArrowRight, ArrowUp, Crosshair, Flask, PencilLine, Play } from "@phosphor-icons/react";
import { errorMessage } from "../api/http";
import { autoCalibrate, pickFolder, sampleFiles, saveCalibration, testTemplate, type Calibration, type TemplateDocument, type TemplateSummary, type TestHandwriting, type TestResult } from "../api/platform";
import { useApp, formatNumber } from "../lib/store";
import { Button, DefaultsButton, Dialog, EmptyState, Field, IconButton, Notice, NumberStepper, PathPicker, StatusBadge } from "../ui";
import { useRestoreDefaults } from "./defaults";
import { DEFAULT_LIGHT_MARKS, lightMarksLevel } from "./LightMarks";
import { DEFAULT_SECOND_MARK, secondMark } from "./SecondMark";
import { ReadingSettings, UNCLEAR_MARK_HELP } from "./ReadingSettings";
import { SheetViewer, type ViewerFocus } from "./SheetViewer";
import { ValuesList } from "./ValuesList";

const NO_CALIBRATION: Calibration = { dx: 0, dy: 0 };
/** Unclear-mark sensitivity of a template that never set one: DEFAULT_LOW_CONFIDENCE_MARGIN in src/generic/fields.py. */
const DEFAULT_UNCLEAR_SENSITIVITY = 8;

export function TestDialog({
	open,
	onClose,
	templateId,
	draftId,
	document,
	markerData,
	onProceed,
	proceedLabel = "Looks right - process all",
	onTemplateChanged,
	aiBoxes,
}: {
	open: boolean;
	onClose: () => void;
	templateId?: string;
	draftId?: string;
	document?: TemplateDocument;
	markerData?: string;
	onProceed?: () => void;
	proceedLabel?: string;
	/** Called after a calibration is saved (a built-in is saved as a new copy). */
	onTemplateChanged?: (template: TemplateSummary) => void;
	/** Handwriting boxes set to AI in the template (from its summary; a posted document says it itself). */
	aiBoxes?: number;
}) {
	const { prefs, setPrefs, toast, ai } = useApp();
	// Handwriting is read as the Process screen's choice reads it: each box as set in the
	// template (With AI check: the boxes set to AI with AI once AI is set up), Without AI, or Don't read (ADR-067).
	const handwritingEngine = prefs.handwriting;
	const boxesSetToAi = document ? document.crator.zones.filter((zone) => zone.kind === "handwriting" && zone.engine !== "local").length : aiBoxes;
	const testUsesAi = handwritingEngine === "template" && ai.configured && (boxesSetToAi ?? 1) > 0;
	const [folder, setFolder] = useState<string | null>(prefs.inputDir);
	const [count, setCount] = useState(5);
	const [running, setRunning] = useState(false);
	const [error, setError] = useState<string | null>(null);
	const [result, setResult] = useState<TestResult | null>(null);
	const [index, setIndex] = useState(0);
	const [selectedColumn, setSelectedColumn] = useState<string | null>(null);
	const [focus, setFocus] = useState<ViewerFocus>(null);
	// Calibration applies to saved library templates (drafts are edited in the drawer).
	const canCalibrate = Boolean(templateId && !draftId && !document);
	const [activeId, setActiveId] = useState(templateId);
	const [samplePaths, setSamplePaths] = useState<string[]>([]);
	const [calibration, setCalibration] = useState<Calibration>(NO_CALIBRATION);
	const testSeq = useRef(0); // the newest sample test; older answers are ignored (W5)
	const [calibrating, setCalibrating] = useState(false);
	const [savingCalibration, setSavingCalibration] = useState(false);
	const [calibrationNote, setCalibrationNote] = useState<string | null>(null);
	const calibrated = calibration.dx !== 0 || calibration.dy !== 0 || calibration.lowConfidenceMargin !== undefined || calibration.lightMarks !== undefined || calibration.secondMark !== undefined;
	const firstRun = useRef(true);
	const restoreDefaults = useRestoreDefaults();

	const choose = async () => {
		try {
			const picked = await pickFolder("Choose a folder with sample sheets");
			setFolder(picked.path);
			setPrefs({ inputDir: picked.path });
		} catch (pickError) {
			if (!errorMessage(pickError).includes("No folder")) setError(errorMessage(pickError));
		}
	};

	const test = async (paths: string[], nextCalibration: Calibration, keepSelection: boolean) => {
		// Only the newest test may show its answer: two nudges in quick succession can be answered
		// out of order, and the older answer showed a calibration that was no longer chosen (inspection W5).
		const seq = ++testSeq.current;
		setRunning(true);
		setError(null);
		try {
			const body = { templateId: activeId, draftId, document, paths, markerData, calibration: canCalibrate && nextCalibration !== NO_CALIBRATION ? nextCalibration : null, handwritingEngine };
			// An agent of round 4 knows only local / ai / off (its "ai" read every box with AI): test offline there.
			const response = await testTemplate(body).catch((testError) => {
				if (handwritingEngine === "template" && errorMessage(testError).includes("must be local, ai or off")) return testTemplate({ ...body, handwritingEngine: "local" });
				throw testError;
			});
			if (seq !== testSeq.current) return;
			setResult(response);
			if (!keepSelection) {
				setIndex(0);
				setSelectedColumn(null);
			}
		} catch (runError) {
			if (seq === testSeq.current) setError(errorMessage(runError, "The test could not run."));
		} finally {
			if (seq === testSeq.current) setRunning(false);
		}
	};

	const run = async () => {
		if (!folder) return;
		setRunning(true);
		setError(null);
		try {
			const sample = await sampleFiles(folder, count, true);
			setSamplePaths(sample.paths);
			await test(sample.paths, calibration, false);
		} catch (runError) {
			setError(errorMessage(runError, "The test could not run."));
			setRunning(false);
		}
	};

	// Re-test the same sheets whenever the calibration changes (debounced).
	useEffect(() => {
		if (firstRun.current) {
			firstRun.current = false;
			return;
		}
		if (!samplePaths.length) return;
		const timer = window.setTimeout(() => void test(samplePaths, calibration, true), 350);
		return () => window.clearTimeout(timer);
	}, [calibration]); // eslint-disable-line react-hooks/exhaustive-deps

	const NUDGE_LIMIT = 40; // the server accepts offsets up to ±40 px
	const nudge = (dx: number, dy: number) => {
		setCalibrationNote(null);
		setCalibration((current) => ({
			...current,
			dx: Math.max(-NUDGE_LIMIT, Math.min(NUDGE_LIMIT, current.dx + dx)),
			dy: Math.max(-NUDGE_LIMIT, Math.min(NUDGE_LIMIT, current.dy + dy)),
		}));
	};

	const runAutoCalibrate = async () => {
		if (!activeId || !samplePaths.length) return;
		setCalibrating(true);
		setCalibrationNote(null);
		try {
			const found = await autoCalibrate({ templateId: activeId, paths: samplePaths, calibration });
			if (found.aligned) {
				setCalibrationNote("The boxes already sit on the marks. No change needed.");
			} else {
				setCalibration((current) => ({ ...current, dx: current.dx + found.dx, dy: current.dy + found.dy }));
				setCalibrationNote(`Moved the boxes ${describeOffset(found.dx, found.dy)} (marks read ${Math.round(found.gain * 100)}% more clearly).${found.atLimit ? " The search reached its limit; check the result and run it again if needed." : ""}`);
			}
		} catch (calibrateError) {
			setCalibrationNote(errorMessage(calibrateError, "Auto-calibration failed."));
		} finally {
			setCalibrating(false);
		}
	};

	const storeCalibration = async () => {
		if (!activeId) return;
		setSavingCalibration(true);
		try {
			const saved = await saveCalibration(activeId, calibration);
			setActiveId(saved.template.id);
			// The saved template now holds this sensitivity and level; show them until the next test reads them back.
			if (calibration.lowConfidenceMargin !== undefined) setResult((current) => (current ? { ...current, lowConfidenceMargin: calibration.lowConfidenceMargin } : current));
			if (calibration.lightMarks !== undefined) setResult((current) => (current ? { ...current, lightMarks: calibration.lightMarks } : current));
			if (calibration.secondMark !== undefined) setResult((current) => (current ? { ...current, secondMark: calibration.secondMark } : current));
			setCalibration(NO_CALIBRATION);
			firstRun.current = true; // the saved template already contains the offset
			setCalibrationNote(null);
			onTemplateChanged?.(saved.template);
			toast("success", saved.copied ? `Saved as "${saved.template.name}"` : "Calibration saved", saved.copied ? "Built-in templates stay unchanged, so the calibration was saved as your own copy." : undefined);
		} catch (saveError) {
			toast("error", "The calibration could not be saved", errorMessage(saveError));
		} finally {
			setSavingCalibration(false);
		}
	};

	// "Use defaults" restores the offset and all reading choices.
	const savedSensitivity = result?.lowConfidenceMargin ?? DEFAULT_UNCLEAR_SENSITIVITY;
	const sensitivity = calibration.lowConfidenceMargin ?? savedSensitivity;
	const savedLightMarks = lightMarksLevel(result?.lightMarks);
	const lightMarks = calibration.lightMarks ?? savedLightMarks;
	const savedSecondMark = secondMark(result?.secondMark);
	const second = calibration.secondMark ?? savedSecondMark;
	const calibrationIsDefault = calibration.dx === 0 && calibration.dy === 0 && sensitivity === DEFAULT_UNCLEAR_SENSITIVITY && lightMarks === DEFAULT_LIGHT_MARKS && second === DEFAULT_SECOND_MARK;
	const restoreCalibrationDefaults = () => {
		const previous = calibration;
		const previousNote = calibrationNote;
		restoreDefaults(
			() => {
				setCalibrationNote(null);
				const defaults: Calibration = { dx: 0, dy: 0 };
				if (savedSensitivity !== DEFAULT_UNCLEAR_SENSITIVITY) defaults.lowConfidenceMargin = DEFAULT_UNCLEAR_SENSITIVITY;
				if (savedLightMarks !== DEFAULT_LIGHT_MARKS) defaults.lightMarks = DEFAULT_LIGHT_MARKS;
				if (savedSecondMark !== DEFAULT_SECOND_MARK) defaults.secondMark = DEFAULT_SECOND_MARK;
				setCalibration(defaults.lowConfidenceMargin === undefined && defaults.lightMarks === undefined && defaults.secondMark === undefined ? NO_CALIBRATION : defaults);
			},
			() => {
				setCalibration(previous);
				setCalibrationNote(previousNote);
			},
		);
	};

	const sheet = result?.sheets[index];
	const summary = useMemo(() => {
		if (!result) return null;
		const counts = { ok: 0, review: 0, error: 0 };
		let total = 0;
		let written = 0;
		for (const item of result.sheets) {
			counts[item.status] += 1;
			total += item.timing?.total ?? 0;
			if (writtenOn(item.issues)) written += 1;
		}
		return { counts, written, avg: result.sheets.length ? total / result.sheets.length : 0 };
	}, [result]);

	return (
		<Dialog
			open={open}
			onClose={onClose}
			title="Test on sample sheets"
			description="Reads a few real sheets with exactly the same engine as a full run, so you can confirm the template before processing thousands."
			size="xwide"
			footer={
				<>
					<Button onClick={onClose}>Close</Button>
					{onProceed && result && (
						<Button variant="primary" icon={<Play size={14} weight="fill" />} onClick={onProceed} disabled={calibrated} title={calibrated ? "Save the calibration first" : undefined}>
							{proceedLabel}
						</Button>
					)}
				</>
			}
		>
			<div className="col gap-4">
				<div className="test-setup">
					<Field label="Sample folder">
						<PathPicker value={folder} placeholder="Choose a folder with filled sheets" onPick={choose} />
					</Field>
					<Field label="Sheets">
						<NumberStepper value={count} onChange={setCount} min={1} max={12} ariaLabel="Number of sample sheets" />
					</Field>
					<Button variant="primary" icon={<Flask size={15} />} onClick={run} loading={running} disabled={!folder}>
						Run test
					</Button>
				</div>
				{testUsesAi && (
					<p className="xsmall muted hw-note">
						<PencilLine size={13} aria-hidden />
						<span>The boxes set to AI are read with AI: one request per sample sheet. Choose Without AI on the Process screen to test without AI.</span>
					</p>
				)}
				{error && <Notice tone="error">{error}</Notice>}
				{!result && !running && !error && (
					<EmptyState icon={<Flask size={22} />} title="Pick a few filled sheets">
						CRATOR picks sheets spread through the folder, so you see the start, middle and end of the batch.
					</EmptyState>
				)}
				{result && sheet && summary && (
					<>
						<div className="row wrap gap-3">
							<span className="badge ok">{summary.counts.ok} OK</span>
							{summary.counts.review > 0 && <span className="badge review">{summary.counts.review} {summary.counts.review === 1 ? "needs" : "need"} review</span>}
							{summary.counts.error > 0 && <span className="badge error">{summary.counts.error} {summary.counts.error === 1 ? "error" : "errors"}</span>}
							{summary.written > 0 && (
								<span className="badge info" data-tip="Printed details written on" data-tip-desc={WRITTEN_ON_HELP}>
									<PencilLine size={12} aria-hidden />
									{summary.written} printed details written on
								</span>
							)}
							<span className="small muted">
								About {formatNumber(summary.avg, 0)} ms per sheet on one thread (full runs use every core).
							</span>
						</div>
						{result.handwriting && (
							<p className="small secondary-text hw-note">
								<PencilLine size={14} aria-hidden />
								<span>{testHandwritingText(result.handwriting)}</span>
							</p>
						)}
						{canCalibrate && (
							<div className="calibrate-bar">
								<div className="calibrate-head">
									<div className="col" style={{ gap: 2, minWidth: 0 }}>
										<strong className="small">Calibrate</strong>
										<span className="xsmall muted">If the boxes sit off the bubbles on every sheet, move them all at once.</span>
									</div>
									<DefaultsButton onClick={restoreCalibrationDefaults} isDefault={calibrationIsDefault} what="the box offset and how marks are read" />
								</div>
								<Button size="sm" icon={<Crosshair size={14} />} onClick={runAutoCalibrate} loading={calibrating} disabled={running}>
									Auto-calibrate
								</Button>
								<div className="nudge-pad" role="group" aria-label="Move every box">
									<IconButton label="Move left" size="sm" onClick={() => nudge(-2, 0)} disabled={calibration.dx <= -NUDGE_LIMIT}>
										<ArrowLeft size={13} />
									</IconButton>
									<IconButton label="Move up" size="sm" onClick={() => nudge(0, -2)} disabled={calibration.dy <= -NUDGE_LIMIT}>
										<ArrowUp size={13} />
									</IconButton>
									<IconButton label="Move down" size="sm" onClick={() => nudge(0, 2)} disabled={calibration.dy >= NUDGE_LIMIT}>
										<ArrowDown size={13} />
									</IconButton>
									<IconButton label="Move right" size="sm" onClick={() => nudge(2, 0)} disabled={calibration.dx >= NUDGE_LIMIT}>
										<ArrowRight size={13} />
									</IconButton>
									<span className="xsmall num muted nudge-value">{describeOffset(calibration.dx, calibration.dy)}</span>
								</div>
								<label className="row xsmall" style={{ gap: 6 }} data-tip="Unclear-mark sensitivity" data-tip-desc={`${UNCLEAR_MARK_HELP} Default ${DEFAULT_UNCLEAR_SENSITIVITY}.${second === "decide" ? " With Decide: used for roll numbers and other codes, and for the standard reading (Intelligence off)." : ""}`}>
									Unclear-mark sensitivity
									<NumberStepper
										value={sensitivity}
										onChange={(value) => setCalibration((current) => (value === (current.lowConfidenceMargin ?? savedSensitivity) ? current : { ...current, lowConfidenceMargin: value }))}
										min={0}
										max={40}
										ariaLabel="Unclear-mark sensitivity"
									/>
								</label>
								{calibrated && (
									<span className="calibrate-save">
										<Button size="sm" variant="ghost" onClick={() => (setCalibration(NO_CALIBRATION), setCalibrationNote(null))} data-tip="Discard changes" data-tip-desc="Goes back to the calibration saved in the template.">
											Discard
										</Button>
										<Button size="sm" variant="primary" onClick={storeCalibration} loading={savingCalibration} disabled={running}>
											Save calibration
										</Button>
									</span>
								)}
								<ReadingSettings
									light={lightMarks} second={second} disabled={running || savingCalibration}
									onLightChange={(level) =>
										setCalibration((current) => {
											// The saved level is stored as no change; the same value again changes nothing (no re-test).
											const next = level === savedLightMarks ? undefined : level;
											return current.lightMarks === next ? current : { ...current, lightMarks: next };
										})
									}
									onSecondChange={(value) => setCalibration((current) => ({
										...current, secondMark: value === savedSecondMark ? undefined : value,
									}))}
								/>
							</div>
						)}
						{calibrationNote && <Notice tone="info">{calibrationNote}</Notice>}
						<div className={`test-layout ${canCalibrate ? "with-calibrate" : ""}`}>
							<div className="test-list" role="listbox" aria-label="Sample sheets">
								{result.sheets.map((item, itemIndex) => (
									<button key={item.path} type="button" role="option" aria-selected={itemIndex === index} className="test-item" onClick={() => setIndex(itemIndex)}>
										<span className="truncate">{item.file}</span>
										<StatusBadge status={item.status} />
										{writtenOn(item.issues) && (
											<span className="xsmall test-item-note">
												<PencilLine size={12} aria-hidden />
												Written on
											</span>
										)}
									</button>
								))}
							</div>
							<SheetViewer
								imageUrl={sheet.image ?? null}
								extent={result.extent ?? null}
								pageDimensions={result.pageDimensions}
								overlay={result.overlay}
								marked={sheet.marked}
								issues={sheet.issues}
								aligned={sheet.aligned}
								selectedColumn={selectedColumn}
								focus={focus}
								onSelectColumn={(column) => {
									setSelectedColumn(column);
									setFocus({ column, nonce: Date.now() });
								}}
								zoneValues={sheet.values}
							/>
							<ValuesList
								columns={result.columns}
								values={sheet.values}
								issues={sheet.issues}
								selectedColumn={selectedColumn}
								onSelect={(column) => {
									setSelectedColumn(column);
									setFocus({ column, nonce: Date.now() });
								}}
							/>
						</div>
					</>
				)}
			</div>
		</Dialog>
	);
}

const WRITTEN_ON_HELP = "A student wrote on the printed details (a name, a class): a run puts 1 in the Correction column of the result files for these sheets, for the team to check.";

/** Whether a sample sheet has the printed-details check's note (src/generic/printed_check.py), as a run marks it. */
function writtenOn(issues: { code: string }[]): boolean {
	return issues.some((issue) => issue.code === "pr_marked");
}

/** One line on how the test read the handwriting (as the Process screen's Handwriting choice reads it). */
function testHandwritingText(hw: TestHandwriting): string {
	const quote = (names: string[]) => names.map((name) => `“${name}”`).join(", ");
	if (hw.reader === "off") return "Handwriting is not read: Don\u2019t read is chosen on the Process screen.";
	const blank = hw.skipped.length ? ` ${quote(hw.skipped)} ${hw.skipped.length === 1 ? "holds" : "hold"} several values, which only AI can read: ${hw.skipped.length === 1 ? "it stays" : "they stay"} blank.` : "";
	if (hw.noKey) {
		// As set in the template without an AI key: read as a run reads them.
		if (!(hw.aiReadOffline ?? []).length) return `AI is not set up on this computer, so ${quote(hw.skipped)} ${hw.skipped.length === 1 ? "stays" : "stay"} blank: ${hw.skipped.length === 1 ? "it holds" : "they hold"} several values, which only AI can read.`;
		return `AI is not set up on this computer, so the boxes set to AI${hw.skipped.length ? " that this computer can read" : ""} were read on this computer, as a run reads them.${blank}`;
	}
	if (hw.ai.length) {
		const failed = hw.failed ? ` AI could not read them on ${hw.failed} sample ${hw.failed === 1 ? "sheet" : "sheets"}: ${hw.error ?? "no answer"}.` : "";
		const offline = hw.offline.length ? " The boxes set to Offline were read on this computer." : "";
		return `The boxes set to AI were read with AI: one request per sample sheet (testing the same sheets again reuses the answers).${offline}${failed}`;
	}
	if (hw.reader === "local") return `Handwriting read on this computer: Without AI is chosen on the Process screen.${blank}`;
	return `Handwriting read on this computer, as set in the template.${blank}`;
}

function describeOffset(dx: number, dy: number): string {
	if (!dx && !dy) return "not moved";
	const parts = [];
	if (dx) parts.push(`${Math.abs(dx)} px ${dx > 0 ? "right" : "left"}`);
	if (dy) parts.push(`${Math.abs(dy)} px ${dy > 0 ? "down" : "up"}`);
	return parts.join(", ");
}
