import { Trash } from "@phosphor-icons/react";
import type { ReactNode } from "react";
import { PRINT_BOX_DETAILS, type PrintBox, type PrintBoxDetail, type Zone } from "../api/platform";
import { titleProblem } from "../lib/resultColumns";
import { Button, Field, Switch } from "../ui";

/** The detail of AI's answer a print box's column takes, in words (ADR-068). */
export const DETAIL_LABEL: Record<PrintBoxDetail, string> = {
	name: "Student's name",
	class: "Class",
	section: "Section",
	subject: "Subject",
	parent: "Parent's name",
};

/** The column a detail's corrected value goes into unless the user names another. */
export const DETAIL_COLUMN: Record<PrintBoxDetail, string> = {
	name: "Name_Corrected",
	class: "Class_Corrected",
	section: "Section_Corrected",
	subject: "Subject_Corrected",
	parent: "Parent_Name_Corrected",
};

/**
 * Why the print boxes' value columns cannot be saved as they are (src/generic/fields.py says the same), or null.
 * ``taken``: the columns the template's other fields, groups and zones write (``model.columnWriters`` without this
 * window): AI's corrected value would be laid over that reading on every marked sheet.
 */
export function valueColumnProblem(boxes: PrintBox[], index: number, taken: ReadonlyArray<{ column: string; owner: string }> = []): string | null {
	const box = boxes[index];
	if (!box?.detail) return null;
	const column = (box.column ?? "").trim();
	if (!column) return "Name the column.";
	if (column.includes(".")) return "A column name cannot contain a full stop.";
	const problem = titleProblem(column);
	if (problem) return problem;
	for (const [other, item] of boxes.entries()) {
		if (other === index || !item.detail) continue;
		if ((item.column ?? "").trim() === column && item.detail !== box.detail) return `"${column}" holds another detail (${item.name}).`;
		if (item.detail === box.detail && (item.column ?? "").trim() !== column && other < index) return `${DETAIL_LABEL[box.detail]} goes into "${item.column}" already (${item.name}).`;
	}
	const writer = taken.find((item) => item.column === column);
	if (writer) return `"${column}" is a column of ${writer.owner} already: give the corrected value a column of its own.`;
	return null;
}

/**
 * The side panel of a correction window (SilverZone, ADR-064, src/generic/correction.py): a sheet a student wrote on
 * anywhere in the window gets 1 in the Correction column. Its print boxes say where each detail is printed (the check
 * treats print there as print and anything else as writing); each is drawn on the sheet like a handwriting value's own
 * box. A print box may name a column for its corrected value (ADR-068): with Check with AI, AI reads the whole
 * corrected value of that detail on the sheets it marks.
 */
export function CorrectionWindowPanel({
	zone,
	onChange,
	drawing,
	onDraw,
	readOnly,
	nameInput,
	taken = [],
}: {
	zone: Zone;
	onChange: (patch: Partial<Zone>) => void;
	/** The print box being drawn on the sheet, or null. */
	drawing: number | null;
	/** Start drawing that box on the sheet (null: stop). */
	onDraw?: (index: number | null) => void;
	readOnly?: boolean;
	/** The side panel's text box (applies on leaving it): the box's name. */
	nameInput: (value: string, onCommit: (value: string) => void, ariaLabel: string) => ReactNode;
	/** The columns the template's other fields, groups and zones write (``valueColumnProblem``). */
	taken?: ReadonlyArray<{ column: string; owner: string }>;
}) {
	const boxes: PrintBox[] = zone.printBoxes ?? [];
	const setBoxes = (next: PrintBox[]) => onChange({ printBoxes: next });
	const rename = (index: number, name: string) => setBoxes(boxes.map((box, i) => (i === index ? { ...box, name: name.trim() || box.name } : box)));
	const setDetail = (index: number, detail: PrintBoxDetail | "") =>
		setBoxes(
			boxes.map((box, i) => {
				if (i !== index) return box;
				const { detail: _detail, column: _column, ...rest } = box;
				if (!detail) return rest;
				// A detail another box already sends to a column (the second line of a parent's name): the same column.
				const shared = boxes.find((other, j) => j !== index && other.detail === detail && other.column)?.column;
				return { ...rest, detail, column: shared ?? DETAIL_COLUMN[detail] };
			}),
		);
	const setColumn = (index: number, column: string) => setBoxes(boxes.map((box, i) => (i === index && box.detail ? { ...box, column: column.trim().replace(/\s+/g, " ") } : box)));
	const remove = (index: number) => {
		if (drawing !== null) onDraw?.(null);
		setBoxes(boxes.filter((_, i) => i !== index));
	};
	const add = () => {
		// A new box starts as the whole window; drawing it on the sheet sets its place.
		setBoxes([...boxes, { name: `Printed detail ${boxes.length + 1}`, rect: [...zone.rect] as PrintBox["rect"] }]);
		onDraw?.(boxes.length);
	};
	const anyValue = boxes.some((box) => box.detail);
	return (
		<div className="inspector-section correction-window">
			<p className="xsmall muted">
				A sheet with a correction in this window (handwriting beside, above, below or over a printed detail, a line through printed text, a circle round a detail; not a tick or a stray mark) gets 1 in the Correction column of the result files, 0 otherwise, and a blank when it could not be checked. The printed details themselves are not read; a print box can name a column for the detail's corrected value.
			</p>
			<Field label="Print boxes" help="Where each detail is printed. Print inside a box is the sheet's own; ink that does not look like it is writing. Everywhere else in the window, what the template's picture shows is print.">
				<div className="col gap-2">
					{boxes.map((box, index) => {
						const problem = valueColumnProblem(boxes, index, taken);
						return (
							<div key={index} className="print-box" data-print-box={box.name}>
								<div className="row gap-1">
									{nameInput(box.name, (name) => rename(index, name), "Print box name")}
									<button type="button" className="icon-btn sm" aria-label="Remove print box" data-tip="Remove print box" onClick={() => remove(index)} disabled={readOnly}>
										<Trash size={13} />
									</button>
								</div>
								<div className="row gap-1 value-box-row">
									<span className="xsmall muted">{drawing === index ? "Drag on the sheet inside the window. Esc cancels." : `${box.rect[2]} x ${box.rect[3]} at ${box.rect[0]}, ${box.rect[1]}`}</span>
									<span className="grow" />
									{onDraw && (
										<Button size="sm" variant={drawing === index ? "primary" : "ghost"} onClick={() => onDraw(drawing === index ? null : index)} disabled={readOnly} data-tip={drawing === index ? "Stop drawing" : "Draw where this detail is printed"}>
											{drawing === index ? "Cancel" : "Redraw box"}
										</Button>
									)}
								</div>
								<div className="row gap-1 value-box-row">
									<span className="xsmall muted">Corrected value</span>
									<select
										className="select sm"
										value={box.detail ?? ""}
										onChange={(event) => setDetail(index, event.target.value as PrintBoxDetail | "")}
										disabled={readOnly}
										aria-label="Corrected value"
										data-tip="The whole corrected value of this detail, read by AI on the sheets it finds a correction on, goes into a column of its own"
									>
										<option value="">None</option>
										{PRINT_BOX_DETAILS.map((detail) => (
											<option key={detail} value={detail}>
												{DETAIL_LABEL[detail]}
											</option>
										))}
									</select>
								</div>
								{box.detail && (
									<div className="col gap-1">
										{nameInput(box.column ?? "", (column) => setColumn(index, column), "Column of the corrected value")}
										{problem && <span className="xsmall error-text">{problem}</span>}
									</div>
								)}
							</div>
						);
					})}
					<Button size="sm" variant="ghost" onClick={add} disabled={readOnly}>
						Add print box
					</Button>
				</div>
			</Field>
			{anyValue && (
				<p className="xsmall muted">
					Corrected values: on a sheet whose Correction AI makes 1, AI reads the whole corrected value of each detail named above (the printed value with the handwritten change). Blank when that detail was not corrected; when AI cannot read it for sure, blank and the column is listed in Handwriting To Check. They need Check with AI: without AI the columns stay blank.
				</p>
			)}
			<Switch
				checked={zone.ai === true}
				onChange={(value) => onChange({ ai: value })}
				disabled={readOnly}
				label="Check with AI"
				description="A sheet where the check finds a mark in this window is sent to AI, and AI decides its Correction: the picture of this window (with the printed details) goes to Google, one more request for each such sheet, and one more for the corrected values of each sheet AI marks. With Without AI or Don’t read on the Process screen, without an AI key, or when AI gives no answer, the check on this computer decides and the value columns stay blank."
			/>
			{(zone.ignore?.length ?? 0) > 0 && <p className="xsmall muted">Areas left out of the check: {zone.ignore!.length} (set in the template file).</p>}
			<p className="xsmall muted">Barcodes and other boxes inside the window are left out of the check.</p>
		</div>
	);
}
