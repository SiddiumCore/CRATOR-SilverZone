import { useEffect, useState } from "react";
import type { Reading } from "../api/platform";
import { BubbleCheck, Button, Dialog } from "../ui";

type FileKind = "xlsx" | "csv";

/**
 * "Save readings" on Results (in-house; owner, 4 November 2026): the whole batch in the answers and the
 * file types ticked, each as a new file in the results folder. The batch's result files (the ones the
 * Intelligence switch chooses) are not touched.
 */
export function SaveReadingsDialog({
	open,
	onClose,
	batchName,
	saving,
	onSave,
}: {
	open: boolean;
	onClose: () => void;
	batchName: string;
	saving: boolean;
	onSave: (readings: Reading[], formats: FileKind[]) => void;
}) {
	const [readings, setReadings] = useState<Record<Reading, boolean>>({ intelligent: true, standard: true });
	const [formats, setFormats] = useState<Record<FileKind, boolean>>({ xlsx: true, csv: true });
	useEffect(() => {
		if (open) {
			setReadings({ intelligent: true, standard: true });
			setFormats({ xlsx: true, csv: true });
		}
	}, [open]);
	const chosenReadings = (["intelligent", "standard"] as const).filter((reading) => readings[reading]);
	const chosenFormats = (["xlsx", "csv"] as const).filter((kind) => formats[kind]);
	const example = `${batchName} - ${chosenReadings[0] === "standard" ? "Standard" : "Intelligent"} - date and time`;

	return (
		<Dialog
			open={open}
			onClose={() => !saving && onClose()}
			title="Save readings"
			description="Save the whole batch with the answers you tick, each as its own file. The batch's result files stay as they are."
			dismissable={!saving}
			footer={
				<>
					<Button onClick={onClose} disabled={saving}>
						Cancel
					</Button>
					<Button variant="primary" onClick={() => onSave([...chosenReadings], [...chosenFormats])} disabled={!chosenReadings.length || !chosenFormats.length} loading={saving}>
						Save
					</Button>
				</>
			}
		>
			<div className="col gap-3">
				<div className="col gap-2" role="group" aria-label="Answers">
					<span className="field-label">Answers</span>
					<BubbleCheck square checked={readings.intelligent} onChange={(on) => setReadings((current) => ({ ...current, intelligent: on }))} disabled={saving} label="Intelligent: by the marking rules (Intelligence on)" />
					<BubbleCheck square checked={readings.standard} onChange={(on) => setReadings((current) => ({ ...current, standard: on }))} disabled={saving} label="Standard reading (Intelligence off)" />
				</div>
				<div className="col gap-2" role="group" aria-label="Files">
					<span className="field-label">Files</span>
					<BubbleCheck square checked={formats.xlsx} onChange={(on) => setFormats((current) => ({ ...current, xlsx: on }))} disabled={saving} label="Excel" />
					<BubbleCheck square checked={formats.csv} onChange={(on) => setFormats((current) => ({ ...current, csv: on }))} disabled={saving} label="CSV" />
				</div>
				<p className="xsmall muted">
					{chosenReadings.length && chosenFormats.length
						? `Each file holds one answer per question, with that reading's Status and Review Notes, and every correction. Saved beside the result files as “${example}”.`
						: "Tick at least one kind of answers and one kind of file."}
				</p>
			</div>
		</Dialog>
	);
}
