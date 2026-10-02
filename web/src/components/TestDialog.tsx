import { useMemo, useState } from "react";
import { Flask, Play } from "@phosphor-icons/react";
import { errorMessage } from "../api/http";
import { pickFolder, sampleFiles, testTemplate, type TemplateDocument, type TestResult } from "../api/platform";
import { useApp, formatNumber } from "../lib/store";
import { Button, Dialog, EmptyState, Field, Notice, NumberStepper, PathPicker, StatusBadge } from "../ui";
import { SheetViewer, type ViewerFocus } from "./SheetViewer";
import { ValuesList } from "./ValuesList";

export function TestDialog({
	open,
	onClose,
	templateId,
	draftId,
	document,
	markerData,
	onProceed,
	proceedLabel = "Looks right - process all",
}: {
	open: boolean;
	onClose: () => void;
	templateId?: string;
	draftId?: string;
	document?: TemplateDocument;
	markerData?: string;
	onProceed?: () => void;
	proceedLabel?: string;
}) {
	const { prefs, setPrefs } = useApp();
	const [folder, setFolder] = useState<string | null>(prefs.inputDir);
	const [count, setCount] = useState(5);
	const [running, setRunning] = useState(false);
	const [error, setError] = useState<string | null>(null);
	const [result, setResult] = useState<TestResult | null>(null);
	const [index, setIndex] = useState(0);
	const [selectedColumn, setSelectedColumn] = useState<string | null>(null);
	const [focus, setFocus] = useState<ViewerFocus>(null);

	const choose = async () => {
		try {
			const picked = await pickFolder("Choose a folder with sample sheets");
			setFolder(picked.path);
			setPrefs({ inputDir: picked.path });
		} catch (pickError) {
			if (!errorMessage(pickError).includes("No folder")) setError(errorMessage(pickError));
		}
	};

	const run = async () => {
		if (!folder) return;
		setRunning(true);
		setError(null);
		try {
			const sample = await sampleFiles(folder, count, true);
			const response = await testTemplate({ templateId, draftId, document, paths: sample.paths, markerData });
			setResult(response);
			setIndex(0);
			setSelectedColumn(null);
		} catch (runError) {
			setError(errorMessage(runError, "The test could not run."));
		} finally {
			setRunning(false);
		}
	};

	const sheet = result?.sheets[index];
	const summary = useMemo(() => {
		if (!result) return null;
		const counts = { ok: 0, review: 0, error: 0 };
		let total = 0;
		for (const item of result.sheets) {
			counts[item.status] += 1;
			total += item.timing?.total ?? 0;
		}
		return { counts, avg: result.sheets.length ? total / result.sheets.length : 0 };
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
						<Button variant="primary" icon={<Play size={14} weight="fill" />} onClick={onProceed}>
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
							{summary.counts.review > 0 && <span className="badge review">{summary.counts.review} need review</span>}
							{summary.counts.error > 0 && <span className="badge error">{summary.counts.error} errors</span>}
							<span className="small muted">
								About {formatNumber(summary.avg, 0)} ms per sheet on one thread (full runs use every core).
							</span>
						</div>
						<div className="test-layout">
							<div className="test-list" role="listbox" aria-label="Sample sheets">
								{result.sheets.map((item, itemIndex) => (
									<button key={item.path} type="button" role="option" aria-selected={itemIndex === index} className="test-item" onClick={() => setIndex(itemIndex)}>
										<span className="truncate">{item.file}</span>
										<StatusBadge status={item.status} />
									</button>
								))}
							</div>
							<SheetViewer
								imageUrl={sheet.image ?? null}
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
