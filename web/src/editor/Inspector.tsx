import { useEffect, useState } from "react";
import { ArrowsClockwise, Copy, Trash } from "@phosphor-icons/react";
import type { BubbleField, FieldKind, FieldRole, TemplateDocument, Zone } from "../api/platform";
import { BubbleCheck, Button, Field, NumberStepper, Segmented, Switch } from "../ui";
import { DIGITS, fieldCount, generateLabels, kindDefaults, nextQuestionNumber, optionCount, VALUE_PRESETS, roleLabel } from "./model";
import { guessTextKind, TEXT_KINDS } from "../lib/textKinds";

const KIND_LABEL: Record<FieldKind, string> = {
	mcq: "Questions",
	truefalse: "True / False",
	integer: "Integer (0-9 per question)",
	matrix: "Matrix match",
	numeric: "Numeric answer",
	id: "Roll / ID number",
	alpha: "Name grid",
	date: "Date",
	choice: "Single choice",
	grid: "Custom grid",
};

function TextInput({ value, onCommit, mono, placeholder, ariaLabel }: { value: string; onCommit: (value: string) => void; mono?: boolean; placeholder?: string; ariaLabel?: string }) {
	const [draft, setDraft] = useState(value);
	useEffect(() => setDraft(value), [value]);
	return (
		<input
			className={`input sm ${mono ? "mono" : ""}`}
			value={draft}
			placeholder={placeholder}
			aria-label={ariaLabel}
			onChange={(event) => setDraft(event.target.value)}
			onBlur={() => draft !== value && onCommit(draft)}
			onKeyDown={(event) => {
				if (event.key === "Enter") (event.target as HTMLInputElement).blur();
				if (event.key === "Escape") setDraft(value);
			}}
		/>
	);
}

function parseValues(text: string): string[] {
	const trimmed = text.trim();
	if (!trimmed) return [];
	const parts = trimmed.includes(",") ? trimmed.split(",") : trimmed.split(/\s+/);
	return parts.map((part) => part.trim()).filter(Boolean);
}

const DATE_FORMATS: Record<string, string[][]> = {
	DDMMYYYY: [["0", "1", "2", "3"], DIGITS, ["0", "1"], DIGITS, ["1", "2"], DIGITS, DIGITS, DIGITS],
	DDMMYY: [["0", "1", "2", "3"], DIGITS, ["0", "1"], DIGITS, DIGITS, DIGITS],
	MMDDYYYY: [["0", "1"], DIGITS, ["0", "1", "2", "3"], DIGITS, ["1", "2"], DIGITS, DIGITS, DIGITS],
	YYYYMMDD: [["1", "2"], DIGITS, DIGITS, DIGITS, ["0", "1"], DIGITS, ["0", "1", "2", "3"], DIGITS],
};

export function FieldInspector({
	field,
	others,
	onChange,
	onDelete,
	onDuplicate,
	onRedetect,
	redetecting,
}: {
	field: BubbleField;
	/** The template's other fields (label clashes, next free question number). */
	others: BubbleField[];
	onChange: (patch: Partial<BubbleField>) => void;
	onDelete: () => void;
	onDuplicate: () => void;
	onRedetect: () => void;
	redetecting: boolean;
}) {
	const joined = Boolean(field.join);
	const perColumnValues = field.values.length > 0 && Array.isArray(field.values[0]);
	const sharedValues = perColumnValues ? [] : (field.values as string[]);
	const labels = Array.isArray(field.labels) ? null : field.labels ?? { prefix: "Q", start: 1 };
	const generated = joined ? [] : generateLabels(field);

	const setKind = (kind: FieldKind) => {
		const defaults = kindDefaults(kind);
		const patch: Partial<BubbleField> = { kind, role: defaults.role, multi: defaults.multi ?? false, join: defaults.join ?? null };
		const axis = defaults.axis ?? field.axis;
		if (axis !== field.axis) patch.axis = axis;
		const options = axis === "rows" ? field.cols : field.rows;
		const values = (defaults.values as string[]) ?? sharedValues;
		patch.values = values.length >= options ? values.slice(0, options) : values;
		if (defaults.join) patch.join = { column: field.join?.column || field.name, ...defaults.join };
		else {
			// Keep the labels (custom names, start number) while they still fit the
			// new kind: one per answer and none used by another field.
			const count = axis === "rows" ? field.rows : field.cols;
			const current = field.labels ?? { prefix: "Q", start: 1 };
			const taken = new Set(others.filter((item) => !item.join).flatMap((item) => generateLabels(item)));
			const fits = (!Array.isArray(current) || current.length === count) && !generateLabels({ ...field, axis, labels: current }).some((label) => taken.has(label));
			if (!fits) {
				patch.labels =
					defaults.role === "question"
						? { ...(Array.isArray(current) ? { prefix: "Q" } : current), start: nextQuestionNumber(others) }
						: Array.from({ length: count }, (_, index) => (count === 1 ? field.name : `${field.name}_${index + 1}`));
			}
		}
		onChange(patch);
	};

	const setGrid = (rows: number, cols: number) => {
		const patch: Partial<BubbleField> = { rows, cols };
		const options = field.axis === "rows" ? cols : rows;
		if (!perColumnValues && sharedValues.length !== options) {
			const preset = VALUE_PRESETS.find((item) => item.values.length === options && item.values[0] === sharedValues[0]);
			patch.values = preset ? preset.values : Array.from({ length: options }, (_, index) => sharedValues[index] ?? String.fromCharCode(65 + index));
		}
		if (perColumnValues) {
			const count = field.axis === "rows" ? rows : cols;
			const lists = field.values as string[][];
			patch.values = Array.from({ length: count }, (_, index) => lists[index] ?? DIGITS.slice(0, options));
		}
		if (Array.isArray(field.labels)) {
			const count = field.axis === "rows" ? rows : cols;
			patch.labels = Array.from({ length: count }, (_, index) => (field.labels as string[])[index] ?? `${field.name}_${index + 1}`);
		}
		onChange(patch);
	};

	return (
		<div className="inspector-body">
			<div className="inspector-section">
				<Field label="Field name">
					<TextInput value={field.name} onCommit={(name) => onChange({ name, ...(joined ? { join: { ...field.join, column: name } } : {}) })} ariaLabel="Field name" />
				</Field>
				<Field label="Type">
					<select className="select sm" value={field.kind} onChange={(event) => setKind(event.target.value as FieldKind)}>
						{(Object.keys(KIND_LABEL) as FieldKind[]).map((kind) => (
							<option key={kind} value={kind}>
								{KIND_LABEL[kind]}
							</option>
						))}
					</select>
				</Field>
				<Field label="Used as">
					<select className="select sm" value={field.role ?? "info"} onChange={(event) => onChange({ role: event.target.value as FieldRole })}>
						{(["question", "identity", "set", "info"] as FieldRole[]).map((role) => (
							<option key={role} value={role}>
								{roleLabel(role)}
							</option>
						))}
					</select>
				</Field>
			</div>

			<div className="inspector-section">
				<h4>Grid</h4>
				<div className="grid-2">
					<Field label="Rows">
						<NumberStepper value={field.rows} onChange={(rows) => setGrid(rows, field.cols)} min={1} max={120} ariaLabel="Rows" />
					</Field>
					<Field label="Columns">
						<NumberStepper value={field.cols} onChange={(cols) => setGrid(field.rows, cols)} min={1} max={60} ariaLabel="Columns" />
					</Field>
				</div>
				<Field label="Each answer is a">
					<Segmented
						size="sm"
						value={field.axis}
						onChange={(axis) => {
							const options = axis === "rows" ? field.cols : field.rows;
							onChange({ axis, values: perColumnValues ? field.values : sharedValues.slice(0, options).concat(Array.from({ length: Math.max(0, options - sharedValues.length) }, (_, index) => String(index + sharedValues.length + 1))) });
						}}
						options={[
							{ value: "rows", label: "Row (options across)" },
							{ value: "cols", label: "Column (options down)" },
						]}
					/>
				</Field>
				<p className="xsmall muted">
					{fieldCount(field)} {field.axis === "rows" ? "rows" : "columns"} × {optionCount(field)} bubbles
				</p>
			</div>

			<div className="inspector-section">
				<h4>Bubble values</h4>
				{field.kind === "date" ? (
					<Field label="Date format">
						<select
							className="select sm"
							defaultValue=""
							onChange={(event) => {
								const format = event.target.value;
								const lists = DATE_FORMATS[format];
								if (!lists) return;
								const rows = Math.max(...lists.map((list) => list.length));
								onChange({ axis: "cols", cols: lists.length, rows, values: lists, join: { ...(field.join ?? {}), column: field.join?.column || field.name } });
							}}
						>
							<option value="" disabled>
								Choose a format…
							</option>
							{Object.keys(DATE_FORMATS).map((format) => (
								<option key={format} value={format}>
									{format}
								</option>
							))}
						</select>
					</Field>
				) : perColumnValues ? (
					<p className="xsmall muted">Each column has its own values (set by the date or numeric format). Change the type to reset.</p>
				) : (
					<>
						<div className="preset-row">
							{VALUE_PRESETS.filter((preset) => preset.values.length === optionCount(field)).map((preset) => (
								<button key={preset.label} type="button" className="chip" aria-pressed={preset.values.join() === sharedValues.join()} onClick={() => onChange({ values: preset.values })}>
									{preset.label}
								</button>
							))}
						</div>
						<Field label="Values" help="Separate with spaces or commas, one per bubble in order.">
							<TextInput mono value={sharedValues.join(" ")} onCommit={(text) => onChange({ values: parseValues(text) })} ariaLabel="Bubble values" />
						</Field>
					</>
				)}
			</div>

			<div className="inspector-section">
				<h4>Output</h4>
				{joined ? (
					<>
						<Field label="Column name" help="All columns are joined into this one value.">
							<TextInput value={field.join?.column ?? field.name} onCommit={(column) => onChange({ join: { ...field.join, column } })} ariaLabel="Column name" />
						</Field>
						{field.kind === "numeric" && (
							<Field label="Decimal point before column" help="Printed point position; blank means a whole number.">
								<TextInput
									mono
									value={Object.keys(field.join?.literals ?? {})[0] ?? ""}
									onCommit={(text) => {
										const position = parseInt(text, 10);
										onChange({ join: { ...field.join, literals: Number.isFinite(position) && position > 0 ? { [String(position)]: "." } : {} } });
									}}
									placeholder="e.g. 3"
									ariaLabel="Decimal position"
								/>
							</Field>
						)}
						<Field label="Expected format (optional)" help="A regular expression, e.g. ^\d{8}$ for an 8-digit roll number.">
							<TextInput mono value={field.pattern ?? ""} onCommit={(pattern) => onChange({ pattern: pattern || null })} placeholder="^\d{6}$" ariaLabel="Validation pattern" />
						</Field>
					</>
				) : labels ? (
					<>
						<div className="grid-3">
							<Field label="Prefix">
								<TextInput value={labels.prefix ?? ""} onCommit={(prefix) => onChange({ labels: { ...labels, prefix } })} ariaLabel="Label prefix" />
							</Field>
							<Field label="Start">
								<NumberStepper value={labels.start} onChange={(start) => onChange({ labels: { ...labels, start } })} min={0} max={9999} ariaLabel="First number" />
							</Field>
							<Field label="Digits">
								<NumberStepper value={labels.pad ?? 0} onChange={(pad) => onChange({ labels: { ...labels, pad } })} min={0} max={5} ariaLabel="Zero padding" />
							</Field>
						</div>
						<p className="xsmall muted mono">{generated.length > 1 ? `${generated[0]}, ${generated[1]} … ${generated[generated.length - 1]}` : generated[0]}</p>
					</>
				) : (
					<Field label="Column names" help="One per answer, separated by commas.">
						<TextInput mono value={(field.labels as string[]).join(", ")} onCommit={(text) => onChange({ labels: text.split(",").map((part) => part.trim()).filter(Boolean) })} ariaLabel="Column names" />
					</Field>
				)}
				<div className="col gap-2">
					{!joined && <Switch checked={Boolean(field.multi)} onChange={(multi) => onChange({ multi })} label="Several marks allowed" description="Off: two marks in one answer are flagged for review." />}
					<BubbleCheck square checked={Boolean(field.required)} onChange={(required) => onChange({ required })} label="Flag when left blank" />
				</div>
			</div>

			<div className="inspector-section">
				<h4>Geometry</h4>
				<div className="grid-2">
					<Field label="X">
						<NumberStepper value={field.origin[0]} onChange={(x) => onChange({ origin: [x, field.origin[1]] })} min={0} max={9999} ariaLabel="Origin X" />
					</Field>
					<Field label="Y">
						<NumberStepper value={field.origin[1]} onChange={(y) => onChange({ origin: [field.origin[0], y] })} min={0} max={9999} ariaLabel="Origin Y" />
					</Field>
					<Field label="Bubble width">
						<NumberStepper value={field.bubble[0]} onChange={(w) => onChange({ bubble: [w, field.bubble[1]] })} min={3} max={200} ariaLabel="Bubble width" />
					</Field>
					<Field label="Bubble height">
						<NumberStepper value={field.bubble[1]} onChange={(h) => onChange({ bubble: [field.bubble[0], h] })} min={3} max={200} ariaLabel="Bubble height" />
					</Field>
					<Field label="Column spacing">
						<NumberStepper value={field.colGap} onChange={(colGap) => onChange({ colGap })} min={1} max={500} step={0.5} decimals={2} ariaLabel="Column spacing" />
					</Field>
					<Field label="Row spacing">
						<NumberStepper value={field.rowGap} onChange={(rowGap) => onChange({ rowGap })} min={1} max={500} step={0.5} decimals={2} ariaLabel="Row spacing" />
					</Field>
				</div>
				<p className="xsmall muted">Arrow keys nudge the selection by 1 px (Shift: 10 px).</p>
			</div>

			<div className="inspector-actions">
				<Button size="sm" icon={<ArrowsClockwise size={14} />} onClick={onRedetect} loading={redetecting}>
					Snap to bubbles
				</Button>
				<Button size="sm" icon={<Copy size={14} />} onClick={onDuplicate}>
					Duplicate
				</Button>
				<Button size="sm" variant="danger" icon={<Trash size={14} />} onClick={onDelete}>
					Delete
				</Button>
			</div>
		</div>
	);
}

export function ZoneInspector({ zone, symbologies, onChange, onDelete, onSnap, snapping }: { zone: Zone; symbologies: Record<string, string>; onChange: (patch: Partial<Zone> & { autoName?: boolean }) => void; onDelete: () => void; onSnap: () => void; snapping: boolean }) {
	const outputs = zone.outputs ?? [{ name: zone.name, hint: "" }];
	return (
		<div className="inspector-body">
			<div className="inspector-section">
				<Field label="Name" help={(zone as Zone & { autoName?: boolean }).autoName ? "Named automatically by position (left to right, top to bottom). Type a name to keep it fixed." : undefined}>
					<TextInput value={zone.name} onCommit={(name) => onChange({ name, autoName: false, ...(zone.kind === "handwriting" && outputs.length <= 1 ? { outputs: [{ name, hint: outputs[0]?.hint ?? "" }] } : {}) })} ariaLabel="Zone name" />
				</Field>
				{zone.value && (
					<p className="small">
						Read on the reference sheet: <strong className="mono">{zone.value}</strong>
					</p>
				)}
				{(zone.kind === "barcode" || zone.kind === "qr") && <BubbleCheck square checked={zone.required !== false} onChange={(required) => onChange({ required })} label="Flag sheets where the code cannot be read" />}
			</div>
			{zone.kind === "barcode" && (
				<div className="inspector-section">
					<Field label="Barcode type">
						<select className="select sm" value={zone.symbology ?? "any"} onChange={(event) => onChange({ symbology: event.target.value })}>
							{Object.entries(symbologies).map(([value, label]) => (
								<option key={value} value={value}>
									{label}
								</option>
							))}
						</select>
					</Field>
					<p className="xsmall muted">Choosing the exact type is slightly faster and avoids misreads between similar symbologies.</p>
				</div>
			)}
			{zone.kind === "icr" && (
				<div className="inspector-section">
					<div className="grid-2">
						<Field label="Boxes">
							<NumberStepper value={zone.boxes ?? 1} onChange={(boxes) => onChange({ boxes })} min={1} max={60} ariaLabel="Boxes" />
						</Field>
						<Field label="Characters">
							<select className="select sm" value={zone.charset ?? "digits"} onChange={(event) => onChange({ charset: event.target.value })}>
								<option value="digits">Digits 0-9</option>
								<option value="letters">Capital letters</option>
								<option value="alnum">Letters and digits</option>
							</select>
						</Field>
					</div>
					<p className="xsmall muted">Read offline on this computer, about 0.2 ms per character, so it never slows processing.</p>
				</div>
			)}
			{zone.kind === "handwriting" && (
				<div className="inspector-section">
					<Field label="Read with">
						<Segmented
							size="sm"
							value={zone.engine ?? "gemini"}
							onChange={(engine) =>
								onChange(engine === "local" ? { engine, charset: zone.charset && TEXT_KINDS.some((kind) => kind.value === zone.charset) ? zone.charset : guessTextKind(zone.name), outputs: [{ name: zone.name, hint: outputs[0]?.hint ?? "" }] } : { engine, outputs: outputs.map(({ name, hint }) => ({ name, hint })) })
							}
							options={[
								{ value: "gemini", label: "Gemini (most accurate)" },
								{ value: "local", label: "Offline", disabled: outputs.length > 1 && zone.engine !== "local" },
							]}
						/>
					</Field>
					{zone.engine === "local" ? (
						<>
							<Field label="Kind of text" help="Limits what the reader may return, which removes most misreads (an O in a phone number is read as 0).">
								<select className="select sm" value={zone.charset ?? "text"} onChange={(event) => onChange({ charset: event.target.value })}>
									{TEXT_KINDS.map((kind) => (
										<option key={kind.value} value={kind.value}>
											{kind.label}
										</option>
									))}
								</select>
							</Field>
							<p className="xsmall muted">
								Read on this computer, about 20 ms per box, in separate processes so bubble reading keeps its speed. Offline reading gives one value per box, in the column <strong>{zone.name}</strong>: draw one zone for each value (name, mobile, e-mail…). Unclear text is flagged for review.
							</p>
						</>
					) : (
					<Field label="Values in this box" help={outputs.length > 1 ? "Gemini returns one column per value. Add hints so it knows what to read. (Offline reading needs one zone per value.)" : "Gemini returns one column per value. Add hints so it knows what to read."}>
						<div className="col gap-2">
							{outputs.map((output, index) => (
								<div key={index} className="output-row">
									<TextInput value={output.name} onCommit={(name) => onChange({ outputs: outputs.map((item, i) => (i === index ? { ...item, name } : item)), autoName: false })} ariaLabel="Output column" />
									<TextInput value={output.hint ?? ""} placeholder="hint, e.g. mobile number" onCommit={(hint) => onChange({ outputs: outputs.map((item, i) => (i === index ? { ...item, hint } : item)) })} ariaLabel="Output hint" />
									{outputs.length > 1 && (
										<button type="button" className="icon-btn sm" aria-label="Remove value" onClick={() => onChange({ outputs: outputs.filter((_, i) => i !== index) })}>
											<Trash size={13} />
										</button>
									)}
								</div>
							))}
							<Button size="sm" variant="ghost" onClick={() => onChange({ outputs: [...outputs, { name: `${zone.name}_${outputs.length + 1}`, hint: "" }] })}>
								Add value
							</Button>
						</div>
					</Field>
					)}
				</div>
			)}
			<div className="inspector-section">
				<h4>Position</h4>
				<div className="grid-2">
					{(["X", "Y", "Width", "Height"] as const).map((label, index) => (
						<Field key={label} label={label}>
							<NumberStepper value={zone.rect[index]} onChange={(value) => onChange({ rect: zone.rect.map((item, i) => (i === index ? value : item)) as Zone["rect"] })} min={index < 2 ? 0 : 4} max={9999} ariaLabel={label} />
						</Field>
					))}
				</div>
			</div>
			<div className="inspector-actions">
				{(zone.kind === "barcode" || zone.kind === "qr" || zone.kind === "icr") && (
					<Button size="sm" icon={<ArrowsClockwise size={14} />} onClick={onSnap} loading={snapping}>
						{zone.kind === "icr" ? "Detect boxes" : "Read code"}
					</Button>
				)}
				<Button size="sm" variant="danger" icon={<Trash size={14} />} onClick={onDelete}>
					Delete
				</Button>
			</div>
		</div>
	);
}

export function TemplateSettings({ document, onChange }: { document: TemplateDocument; onChange: (patch: Partial<TemplateDocument["crator"]>) => void }) {
	const meta = document.crator;
	const marker = document.preProcessors.find((item) => item.name === "CropOnMarkers");
	return (
		<div className="inspector-body">
			<div className="inspector-section">
				<Field label="Template name">
					<TextInput value={meta.name} onCommit={(name) => onChange({ name })} ariaLabel="Template name" />
				</Field>
				<Field label="Description">
					{/* Only a real change marks the template unsaved; the key re-syncs the text after undo / redo. */}
					<textarea
						className="textarea"
						key={meta.description ?? ""}
						defaultValue={meta.description ?? ""}
						onBlur={(event) => event.target.value !== (meta.description ?? "") && onChange({ description: event.target.value })}
						rows={3}
					/>
				</Field>
			</div>
			<div className="inspector-section">
				<h4>Sheet</h4>
				<p className="small secondary-text">
					Frame {document.pageDimensions[0]} × {document.pageDimensions[1]} px · {marker ? `aligned by corner markers (ratio ${marker.options.sheetToMarkerWidthRatio})` : document.preProcessors.length ? document.preProcessors.map((item) => item.name).join(", ") : "no alignment"}
				</p>
				<Field label="Unclear-mark sensitivity" help="Marks closer than this to the darkness threshold are flagged for review. Higher = more cautious.">
					<NumberStepper value={meta.review?.lowConfidenceMargin ?? 8} onChange={(lowConfidenceMargin) => onChange({ review: { ...(meta.review ?? {}), lowConfidenceMargin } })} min={0} max={40} ariaLabel="Low confidence margin" />
				</Field>
			</div>
		</div>
	);
}
