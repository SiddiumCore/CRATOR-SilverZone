import { Trash } from "@phosphor-icons/react";
import type { ReactNode } from "react";
import type { PrintBox, Zone } from "../api/platform";
import { Button, Field, Switch } from "../ui";

/**
 * The side panel of a correction window (SilverZone, ADR-064, src/generic/correction.py): the details printed on the
 * sheet (names, school, class, codes) are never read; a sheet a student wrote on anywhere in the window gets 1 in the
 * Correction column. Its print boxes say where each detail is printed (the check treats print there as print and
 * anything else as writing); each is drawn on the sheet like a handwriting value's own box.
 */
export function CorrectionWindowPanel({
	zone,
	onChange,
	drawing,
	onDraw,
	readOnly,
	nameInput,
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
}) {
	const boxes: PrintBox[] = zone.printBoxes ?? [];
	const setBoxes = (next: PrintBox[]) => onChange({ printBoxes: next });
	const rename = (index: number, name: string) => setBoxes(boxes.map((box, i) => (i === index ? { ...box, name: name.trim() || box.name } : box)));
	const remove = (index: number) => {
		if (drawing !== null) onDraw?.(null);
		setBoxes(boxes.filter((_, i) => i !== index));
	};
	const add = () => {
		// A new box starts as the whole window; drawing it on the sheet sets its place.
		setBoxes([...boxes, { name: `Printed detail ${boxes.length + 1}`, rect: [...zone.rect] as PrintBox["rect"] }]);
		onDraw?.(boxes.length);
	};
	return (
		<div className="inspector-section correction-window">
			<p className="xsmall muted">
				The details printed on each sheet (names, school, class, codes) are never read and have no column. A sheet with a correction in this window (handwriting beside, above, below or over a printed detail, a line through printed text, a circle round a detail; not a tick or a stray mark) gets 1 in the Correction column of the result files, 0 otherwise, and a blank when it could not be checked.
			</p>
			<Field label="Print boxes" help="Where each detail is printed. Print inside a box is the sheet's own; ink that does not look like it is writing. Everywhere else in the window, what the template's picture shows is print.">
				<div className="col gap-2">
					{boxes.map((box, index) => (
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
						</div>
					))}
					<Button size="sm" variant="ghost" onClick={add} disabled={readOnly}>
						Add print box
					</Button>
				</div>
			</Field>
			<Switch
				checked={zone.ai === true}
				onChange={(value) => onChange({ ai: value })}
				disabled={readOnly}
				label="Check with AI"
				description="A sheet where the check finds a mark in this window is sent to AI with the Google batch, and AI decides its Correction: the picture of this window (with the printed details) goes to Google, one more request at half price for each such sheet. With Without AI or Don’t read on the Process screen, with AI while reading (Settings), without an AI key, or when AI gives no answer, the check on this computer decides."
			/>
			{(zone.ignore?.length ?? 0) > 0 && <p className="xsmall muted">Areas left out of the check: {zone.ignore!.length} (set in the template file).</p>}
			<p className="xsmall muted">Barcodes and other boxes inside the window are left out of the check.</p>
		</div>
	);
}
