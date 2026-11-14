import { ReactNode, useEffect, useRef, useState } from "react";
import {
	AlignBottom,
	AlignCenterHorizontal,
	AlignCenterVertical,
	AlignLeft,
	AlignRight,
	AlignTop,
	ArrowsClockwise,
	ArrowsHorizontal,
	ArrowsOutLineHorizontal,
	ArrowsOutLineVertical,
	ArrowsVertical,
	Copy,
	Lock,
	LockSimpleOpen,
	SealCheck,
	Trash,
} from "@phosphor-icons/react";
import type { BubbleField, FieldKind, FieldRole, IcrFormat, TemplateDocument, Zone, ZoneOutput } from "../api/platform";
import { BubbleCheck, Button, DefaultsButton, Field, IconButton, NumberStepper, Segmented, Switch } from "../ui";
import { axisPatch, DIGITS, fieldCount, generateLabels, gridPatch, kindDefaults, linkedSize, nextQuestionNumber, optionCount, plural, VALUE_PRESETS, roleLabel } from "./model";
import { LinkToggle, useStoredState } from "../ui/workspace";
import { CHECKED_KINDS, guessTextKind, hasForm, kindPatch, TEXT_KINDS } from "../lib/textKinds";
import { DEFAULT_LIGHT_MARKS, lightMarksLevel, withLightMarks } from "../components/LightMarks";
import { DEFAULT_SECOND_MARK, secondMark, withSecondMark } from "../components/SecondMark";
import { ReadingSettings, UNCLEAR_MARK_HELP } from "../components/ReadingSettings";
import { AiKeyDialog } from "../components/AiKey";
import { NotReadChoice, ReadOnceChoice, useReadOnceVerdicts } from "./ReadOnceChoices";
import type { SourceRef } from "../api/drawer";
import { useApp } from "../lib/store";
import { canTakeHint, HintFromField, renameHint } from "./HintFromField";

/** Longest AI instructions for one value and for the whole template (src/generic/fields.py HINT_LIMIT, INSTRUCTIONS_LIMIT). */
const HINT_LIMIT = 1000;
const INSTRUCTIONS_LIMIT = 2000;

/** Kinds whose answers are always joined into one value (digits of a roll number, letters of a name). */
const JOINED_KINDS: FieldKind[] = ["id", "alpha", "date", "numeric"];

export type AlignEdge = "left" | "center" | "right" | "top" | "middle" | "bottom";

/** Alignment commands shared by the options bar and the multi-selection panel. */
export const ALIGN_COMMANDS: Array<{ edge: AlignEdge; label: string; keys: string; icon: ReactNode }> = [
	{ edge: "left", label: "Align left edges", keys: "Alt+A", icon: <AlignLeft size={16} /> },
	{ edge: "center", label: "Align horizontal centres", keys: "Alt+H", icon: <AlignCenterHorizontal size={16} /> },
	{ edge: "right", label: "Align right edges", keys: "Alt+D", icon: <AlignRight size={16} /> },
	{ edge: "top", label: "Align top edges", keys: "Alt+W", icon: <AlignTop size={16} /> },
	{ edge: "middle", label: "Align vertical centres", keys: "Alt+V", icon: <AlignCenterVertical size={16} /> },
	{ edge: "bottom", label: "Align bottom edges", keys: "Alt+S", icon: <AlignBottom size={16} /> },
];

// ------------------------------------------------------------- defaults

/** The field's options as its type sets them; position, size, rows/columns and names are kept. */
export function fieldDefaultsPatch(field: BubbleField): Partial<BubbleField> {
	const defaults = kindDefaults(field.kind);
	const options = optionCount(field);
	const perColumn = field.values.length > 0 && Array.isArray(field.values[0]);
	const patch: Partial<BubbleField> = {
		role: defaults.role,
		multi: defaults.multi ?? false,
		required: false,
		flagUnclear: undefined, // flagged by default
		pattern: null,
		join: defaults.join ? { column: field.join?.column || field.name, ...defaults.join } : null,
	};
	// Per-column values (date formats, signed numeric) are structural: keep them.
	if (!perColumn && defaults.values) {
		const preset = defaults.values as string[];
		patch.values = preset.length >= options ? preset.slice(0, options) : Array.from({ length: options }, (_, index) => preset[index] ?? String(index + 1));
	}
	if (!patch.join && field.join) {
		// Un-joining needs one output name per answer.
		const count = fieldCount(field);
		patch.labels = patch.role === "question" ? { prefix: "Q", start: 1 } : Array.from({ length: count }, (_, index) => (count === 1 ? field.name : `${field.name}_${index + 1}`));
	}
	return patch;
}

function samePatch<T extends object>(target: T, patch: Partial<T>): boolean {
	return Object.entries(patch).every(([key, value]) => JSON.stringify((target as Record<string, unknown>)[key] ?? null) === JSON.stringify(value ?? null));
}

// A missing "required" means what the engine assumes (src/generic/fields.py), so a
// block that was just drawn or detected already counts as using the defaults.
export const fieldIsDefault = (field: BubbleField) => samePatch({ ...field, required: field.required ?? false }, fieldDefaultsPatch(field));

/**
 * The zone's options as its kind sets them; position, size, name and box count are kept.
 * ``engine``: how handwriting is read by default (offline, unless this computer lacks the
 * offline reader and has AI set up; see DrawerEditor).
 */
export function zoneDefaultsPatch(zone: Zone, engine: "gemini" | "local" = "local"): Partial<Zone> {
	const patch: Partial<Zone> = { required: zone.kind === "barcode" || zone.kind === "qr" };
	if (zone.kind === "barcode") patch.symbology = "any";
	if (zone.kind === "icr") {
		patch.charset = "digits";
		patch.format = undefined; // any value
		patch.same = undefined; // differs from sheet to sheet
	}
	if (zone.kind === "icr" || zone.kind === "handwriting") patch.flagUnclear = undefined; // flagged by default
	if (zone.kind === "handwriting") {
		patch.engine = engine;
		patch.charset = engine === "local" ? "text" : undefined;
		patch.outputs = [{ name: zone.name, hint: "" }];
	}
	return patch;
}

export const zoneIsDefault = (zone: Zone, engine: "gemini" | "local" = "local") => samePatch({ ...zone, required: zone.required ?? (zone.kind === "barcode" || zone.kind === "qr") }, zoneDefaultsPatch(zone, engine));

export const TEMPLATE_DEFAULTS = {
	lowConfidenceMargin: 8, lightMarks: DEFAULT_LIGHT_MARKS, secondMark: DEFAULT_SECOND_MARK,
};

/**
 * The box start that keeps a bubble's centre in place when its size changes. Origins are whole pixels, so the centre
 * pixel stays fixed: an even size is centred on it, an odd size half a pixel past it. Stepping the size up and down
 * therefore never moves the circle (rounding each step would drift it half a pixel per step).
 */
export const keepCentre = (origin: number, size: number, next: number) => Math.max(0, Math.floor(origin + size / 2) - Math.floor(next / 2));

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

/**
 * Text that applies while typing (after a short pause), on Enter and when the
 * box loses focus, so the sheet and the layers update without clicking away.
 * Esc puts back the text the box had when it was focused.
 */
function TextInput({ value, onCommit, mono, placeholder, ariaLabel, disabled }: { value: string; onCommit: (value: string) => void; mono?: boolean; placeholder?: string; ariaLabel?: string; disabled?: boolean }) {
	const [draft, setDraft] = useState(value);
	const timer = useRef<number | undefined>(undefined);
	const atFocus = useRef(value);
	const focused = useRef(false);
	const pending = useRef<string | null>(null);
	const commitRef = useRef(onCommit);
	commitRef.current = onCommit;
	// Follow outside changes (undo, another control) unless the user is typing here.
	useEffect(() => {
		if (!focused.current || pending.current === null) setDraft(value);
	}, [value]);
	useEffect(() => () => window.clearTimeout(timer.current), []);
	const flush = (text: string) => {
		window.clearTimeout(timer.current);
		pending.current = null;
		if (text !== value) commitRef.current(text);
	};
	return (
		<input
			className={`input sm ${mono ? "mono" : ""}`}
			value={draft}
			placeholder={placeholder}
			aria-label={ariaLabel}
			disabled={disabled}
			onFocus={() => {
				focused.current = true;
				atFocus.current = value;
			}}
			onChange={(event) => {
				const text = event.target.value;
				setDraft(text);
				pending.current = text;
				window.clearTimeout(timer.current);
				timer.current = window.setTimeout(() => flush(text), 320);
			}}
			onBlur={() => {
				focused.current = false;
				if (pending.current !== null) flush(pending.current);
			}}
			onKeyDown={(event) => {
				if (event.key === "Enter") {
					flush(draft);
					(event.target as HTMLInputElement).blur();
				}
				if (event.key === "Escape") {
					event.stopPropagation();
					window.clearTimeout(timer.current);
					pending.current = null;
					setDraft(atFocus.current);
					if (atFocus.current !== value) commitRef.current(atFocus.current);
					(event.target as HTMLInputElement).blur();
				}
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

/** "Locked in place" note with an Unlock button, shown above a locked item's properties. */
export function LockedNote({ onUnlock }: { onUnlock: () => void }) {
	return (
		<div className="ws-locked-note">
			<Lock size={14} weight="fill" />
			<span>Locked in place: it cannot be moved, resized or deleted.</span>
			<Button size="sm" variant="ghost" icon={<LockSimpleOpen size={13} />} onClick={onUnlock}>
				Unlock
			</Button>
		</div>
	);
}

/** Why nothing in the panel can be changed (a built-in template), as the Templates screen says it. */
export const READ_ONLY_REASON = "Built-in templates are read-only. To change this one, use Copy and edit on the Templates screen.";

/** Note at the top of every panel of a read-only (built-in) template. */
function ReadOnlyNote() {
	return (
		<div className="ws-locked-note">
			<SealCheck size={14} weight="fill" style={{ flexShrink: 0 }} />
			<span>{READ_ONLY_REASON}</span>
		</div>
	);
}

export function FieldInspector({
	field,
	others,
	onChange,
	onRename,
	onDelete,
	onDuplicate,
	onRedetect,
	redetecting,
	onToggleLock,
	readOnly,
}: {
	field: BubbleField;
	/** The template's other fields (label clashes, next free question number). */
	others: BubbleField[];
	/** `coalesce` merges a run of edits to one control (typing) into one undo step. */
	onChange: (patch: Partial<BubbleField>, coalesce?: string) => void;
	/** A typed field name (column names made from the old name follow it; see renamePatch). */
	onRename: (name: string) => void;
	onDelete: () => void;
	onDuplicate: () => void;
	onRedetect: () => void;
	redetecting: boolean;
	onToggleLock: () => void;
	readOnly?: boolean;
}) {
	const locked = Boolean(field.locked);
	const joined = Boolean(field.join);
	const canCombine = !JOINED_KINDS.includes(field.kind) && field.role !== "question" && fieldCount(field) > 1;
	const perColumnValues = field.values.length > 0 && Array.isArray(field.values[0]);
	const sharedValues = perColumnValues ? [] : (field.values as string[]);
	const labels = Array.isArray(field.labels) ? null : field.labels ?? { prefix: "Q", start: 1 };
	const generated = joined ? [] : generateLabels(field);
	const [bubbleLinked, setBubbleLinked] = useStoredState("crator-drawer-link-bubble", true);
	/** A new bubble width or height, the other following it while linked; the bubbles keep their centres. */
	const resizeBubble = (index: 0 | 1, value: number) => {
		const bubble: [number, number] = bubbleLinked ? linkedSize(field.bubble, index, value, 3, 200) : index ? [field.bubble[0], value] : [value, field.bubble[1]];
		onChange({ bubble, origin: [keepCentre(field.origin[0], field.bubble[0], bubble[0]), keepCentre(field.origin[1], field.bubble[1], bubble[1])] });
	};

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

	const setGrid = (rows: number, cols: number) => onChange(gridPatch(field, rows, cols));

	/** One answer chosen per column (e.g. two letter columns: B and B), joined into one value such as BB. */
	const paperTypeSetup = () => {
		const optionsDown = field.rows >= field.cols;
		const axis: BubbleField["axis"] = optionsDown ? "cols" : "rows";
		const options = optionsDown ? field.rows : field.cols;
		const name = /paper|set|booklet|type/i.test(field.name) ? field.name : "Paper_Type";
		onChange({
			kind: "choice",
			role: "set",
			axis,
			multi: false,
			values: Array.from({ length: options }, (_, index) => String.fromCharCode(65 + index)),
			name,
			join: { column: name },
		});
	};

	return (
		<div className="inspector-body">
			{readOnly ? <ReadOnlyNote /> : locked && <LockedNote onUnlock={onToggleLock} />}
			<div className="inspector-section">
				<Field label="Field name">
					<TextInput value={field.name} onCommit={onRename} ariaLabel="Field name" disabled={readOnly} />
				</Field>
				<Field label="Type">
					<select className="select sm" value={field.kind} onChange={(event) => setKind(event.target.value as FieldKind)} disabled={readOnly}>
						{(Object.keys(KIND_LABEL) as FieldKind[]).map((kind) => (
							<option key={kind} value={kind}>
								{KIND_LABEL[kind]}
							</option>
						))}
					</select>
				</Field>
				{field.rows > 1 && field.cols > 1 && Math.min(field.rows, field.cols) <= 3 && field.rows * field.cols <= 30 && !JOINED_KINDS.includes(field.kind) && !(field.role === "set" && joined) && (
					<button
						type="button"
						className="chip quick-setup"
						onClick={paperTypeSetup}
						disabled={readOnly}
						data-tip="Set up as paper type / set"
						data-tip-desc="For boxes where the student marks one letter in each column (A A, B B …). Each column is read down and the letters are joined into one value, e.g. BB."
					>
						Paper type / set (AA, BB …)
					</button>
				)}
				<Field label="Used as">
					<select className="select sm" value={field.role ?? "info"} onChange={(event) => onChange({ role: event.target.value as FieldRole })} disabled={readOnly}>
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
						<NumberStepper value={field.rows} onChange={(rows) => setGrid(rows, field.cols)} min={1} max={120} ariaLabel="Rows" disabled={readOnly} />
					</Field>
					<Field label="Columns">
						<NumberStepper value={field.cols} onChange={(cols) => setGrid(field.rows, cols)} min={1} max={60} ariaLabel="Columns" disabled={readOnly} />
					</Field>
				</div>
				<Field label="Each answer is a">
					<Segmented
						size="sm"
						value={field.axis}
						onChange={(axis) => onChange(axisPatch(field, axis))}
						options={[
							{ value: "rows", label: "Row (options across)", disabled: readOnly },
							{ value: "cols", label: "Column (options down)", disabled: readOnly },
						]}
					/>
				</Field>
				<p className="xsmall muted">
					{plural(fieldCount(field), field.axis === "rows" ? "row" : "column")} × {plural(optionCount(field), "bubble")}
				</p>
			</div>

			<div className="inspector-section">
				<h4>Bubble values</h4>
				{field.kind === "date" ? (
					<Field label="Date format">
						<select
							className="select sm"
							defaultValue=""
							disabled={readOnly}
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
								<button key={preset.label} type="button" className="chip" aria-pressed={preset.values.join() === sharedValues.join()} onClick={() => onChange({ values: preset.values })} disabled={readOnly}>
									{preset.label}
								</button>
							))}
						</div>
						<Field label="Values" help="Separate with spaces or commas, one per bubble in order.">
							<TextInput mono value={sharedValues.join(" ")} onCommit={(text) => onChange({ values: parseValues(text) }, "values")} ariaLabel="Bubble values" disabled={readOnly} />
						</Field>
					</>
				)}
			</div>

			<div className="inspector-section">
				<h4>Output</h4>
				{canCombine && (
					<Switch
						checked={joined}
						onChange={(on) =>
							onChange(
								on
									? { join: { column: field.name } }
									: { join: null, labels: Array.from({ length: fieldCount(field) }, (_, index) => `${field.name}_${index + 1}`) },
							)
						}
						label="Combine into one value"
						description={`Joins the ${field.axis === "rows" ? "rows" : "columns"} into one column, e.g. paper type B + B gives BB.`}
						disabled={readOnly}
					/>
				)}
				{joined ? (
					<>
						<Field label="Column name" help={JOINED_KINDS.includes(field.kind) ? "All columns are joined into this one value." : "The answers are joined into this one value."}>
							<TextInput value={field.join?.column ?? field.name} onCommit={(column) => onChange({ join: { ...field.join, column } }, "column")} ariaLabel="Column name" disabled={readOnly} />
						</Field>
						{field.kind === "numeric" && (
							<Field label="Digits before the point" help="3 = the point is printed after the third column. Leave blank for a whole number.">
								<TextInput
									mono
									value={Object.keys(field.join?.literals ?? {})[0] ?? ""}
									onCommit={(text) => {
										const position = parseInt(text, 10);
										onChange({ join: { ...field.join, literals: Number.isFinite(position) && position > 0 ? { [String(position)]: "." } : {} } }, "decimal");
									}}
									placeholder="e.g. 3"
									ariaLabel="Digits before the point"
									disabled={readOnly}
								/>
							</Field>
						)}
						<Field label="Expected format (optional)" help="A regular expression, e.g. ^\d{8}$ for an 8-digit roll number.">
							<TextInput mono value={field.pattern ?? ""} onCommit={(pattern) => onChange({ pattern: pattern || null }, "pattern")} placeholder="^\d{6}$" ariaLabel="Validation pattern" disabled={readOnly} />
						</Field>
					</>
				) : labels ? (
					<>
						<div className="grid-3">
							<Field label="Prefix">
								<TextInput value={labels.prefix ?? ""} onCommit={(prefix) => onChange({ labels: { ...labels, prefix } }, "prefix")} ariaLabel="Label prefix" disabled={readOnly} />
							</Field>
							<Field label="Start">
								<NumberStepper value={labels.start} onChange={(start) => onChange({ labels: { ...labels, start } })} min={0} max={9999} ariaLabel="First number" disabled={readOnly} />
							</Field>
							<Field label="Digits">
								<NumberStepper value={labels.pad ?? 0} onChange={(pad) => onChange({ labels: { ...labels, pad } })} min={0} max={5} ariaLabel="Zero padding" disabled={readOnly} />
							</Field>
						</div>
						<p className="xsmall muted mono">{generated.length > 1 ? `${generated[0]}, ${generated[1]} … ${generated[generated.length - 1]}` : generated[0]}</p>
					</>
				) : (
					<Field label="Column names" help="One per answer, separated by commas.">
						<TextInput mono value={(field.labels as string[]).join(", ")} onCommit={(text) => onChange({ labels: text.split(",").map((part) => part.trim()).filter(Boolean) }, "labels")} ariaLabel="Column names" disabled={readOnly} />
					</Field>
				)}
				<div className="col gap-2">
					{!joined && <Switch checked={Boolean(field.multi)} onChange={(multi) => onChange({ multi })} label="Several marks allowed" description="Off: two marks in one answer are flagged for review." disabled={readOnly} />}
					<BubbleCheck square checked={Boolean(field.required)} onChange={(required) => onChange({ required })} label="Flag when left blank" disabled={readOnly} />
					{/* Off for a paper type the barcode also gives (owner, 4 November 2026): read and written, never sent to review. */}
					<span data-tip="Flag for review" data-tip-desc="Off: this block is still read and written to the result files, but an unclear, light or double mark in it never sends a sheet to review. Flag when left blank and the expected format still apply.">
						<BubbleCheck square checked={field.flagUnclear !== false} onChange={(on) => onChange({ flagUnclear: on ? undefined : false })} label={joined || !field.multi ? "Flag unclear or double marks for review" : "Flag unclear marks for review"} disabled={readOnly} />
					</span>
				</div>
			</div>

			<div className="inspector-section">
				<h4>Geometry</h4>
				<div className="grid-2">
					<Field label="X">
						<NumberStepper value={field.origin[0]} onChange={(x) => onChange({ origin: [x, field.origin[1]] })} min={0} max={9999} ariaLabel="Origin X" disabled={locked || readOnly} />
					</Field>
					<Field label="Y">
						<NumberStepper value={field.origin[1]} onChange={(y) => onChange({ origin: [field.origin[0], y] })} min={0} max={9999} ariaLabel="Origin Y" disabled={locked || readOnly} />
					</Field>
					<Field label="Bubble width">
						<div className="linked-size with-link">
							<NumberStepper value={field.bubble[0]} onChange={(w) => resizeBubble(0, w)} min={3} max={200} ariaLabel="Bubble width" disabled={locked || readOnly} />
							<LinkToggle linked={bubbleLinked} onToggle={() => setBubbleLinked(!bubbleLinked)} disabled={locked || readOnly} />
						</div>
					</Field>
					<Field label="Bubble height">
						<div className="linked-size">
							<NumberStepper value={field.bubble[1]} onChange={(h) => resizeBubble(1, h)} min={3} max={200} ariaLabel="Bubble height" disabled={locked || readOnly} />
						</div>
					</Field>
					<Field label="Column spacing">
						<NumberStepper value={field.colGap} onChange={(colGap) => onChange({ colGap })} min={1} max={500} step={0.5} decimals={2} ariaLabel="Column spacing" disabled={locked || readOnly} />
					</Field>
					<Field label="Row spacing">
						<NumberStepper value={field.rowGap} onChange={(rowGap) => onChange({ rowGap })} min={1} max={500} step={0.5} decimals={2} ariaLabel="Row spacing" disabled={locked || readOnly} />
					</Field>
				</div>
				{!readOnly && <p className="xsmall muted">Arrow keys nudge the selection by 1 px (Shift: 10 px).</p>}
			</div>

			<div className="inspector-actions">
				<Button size="sm" icon={<ArrowsClockwise size={14} />} onClick={onRedetect} loading={redetecting} disabled={locked || readOnly} data-tip="Snap to bubbles" data-tip-desc="Re-reads the printed bubbles under this block and fits rows, columns and spacing to them.">
					Snap to bubbles
				</Button>
				<Button size="sm" icon={locked ? <LockSimpleOpen size={14} /> : <Lock size={14} />} onClick={onToggleLock} disabled={readOnly} data-tip={locked ? "Unlock" : "Lock in place"} data-tip-key="Ctrl+/">
					{locked ? "Unlock" : "Lock"}
				</Button>
				<Button size="sm" icon={<Copy size={14} />} onClick={onDuplicate} disabled={readOnly} data-tip="Duplicate" data-tip-key="Ctrl+D">
					Duplicate
				</Button>
				<Button size="sm" variant="danger" icon={<Trash size={14} />} onClick={onDelete} disabled={locked || readOnly} data-tip="Delete" data-tip-key="Del">
					Delete
				</Button>
			</div>
		</div>
	);
}

/** The ICR zone's expected value (stored as `format`, src/generic/fields.py): what each option checks after reading. */
const ICR_FORMAT_OPTIONS: Array<{ value: IcrFormat | ""; label: string; help: string }> = [
	{ value: "", label: "Any value", help: "Flags a sheet when the reader is unsure of a character." },
	{ value: "full", label: "Every box filled", help: "Also flags a sheet when a box is left empty, e.g. a mobile number with 9 digits in 10 boxes." },
	{ value: "date-dmy", label: "Date: day, month, year", help: "Read as DD MM YYYY. Also flags dates that do not exist (month 13, 31 April) and years after next year." },
	{ value: "date-mdy", label: "Date: month, day, year", help: "Read as MM DD YYYY. Also flags dates that do not exist (month 13, 31 April) and years after next year." },
	{ value: "date-ymd", label: "Date: year, month, day", help: "Read as YYYY MM DD. Also flags dates that do not exist (month 13, 31 April) and years after next year." },
	{
		value: "class",
		label: "Class (1 to 12)",
		help: "The box is read as a whole: 4, 04, 4th, IV, iv or 4A are all read as 4. Flags the sheet when the class is unclear.",
	},
];

function IcrFormatField({ zone, onChange, readOnly }: { zone: Zone; onChange: (patch: Partial<Zone>) => void; readOnly?: boolean }) {
	const value = zone.format ?? "";
	const isDate = value.startsWith("date-");
	const charset = zone.charset ?? "digits";
	const boxes = zone.boxes ?? 1;
	// A date is checked when its digits fill 8 boxes (4-digit year) or 6 (2-digit year).
	const dateProblem = charset !== "digits" ? "A date is read with Digits 0-9." : boxes !== 8 && boxes !== 6 ? `A date needs 8 boxes (DD MM YYYY) or 6 (DD MM YY), not ${boxes}.` : "";
	// Why the date options are greyed out (a native option shows no tooltip of the app's own).
	const dateRule = charset !== "digits" ? "The date options need Digits 0-9." : boxes !== 8 && boxes !== 6 ? "A date needs 8 boxes (DD MM YYYY) or 6 (DD MM YY)." : "";
	// A class is one box read as a whole.
	const classRule = boxes !== 1 ? "A class is written in one box." : "";
	const classProblem = value === "class" && classRule ? `A class is written in one box, not ${boxes}. Until then the box is read as any value.` : undefined;
	const option = ICR_FORMAT_OPTIONS.find((item) => item.value === value) ?? ICR_FORMAT_OPTIONS[0];
	const base = isDate && boxes === 6 ? option.help.replace("YYYY", "YY").replace(" and years after next year", "") : option.help;
	const help = !isDate && value !== "class" && dateRule ? `${base} ${dateRule}` : base;
	const unavailable = (item: IcrFormat | "") => (item.startsWith("date-") ? dateRule : item === "class" ? classRule : "");
	return (
		<Field label="Expected value" help={help} error={isDate && dateProblem ? `${dateProblem} Until then the date is not checked.` : classProblem}>
			<select className="select sm" value={value} onChange={(event) => onChange({ format: (event.target.value || undefined) as IcrFormat | undefined })} disabled={readOnly} aria-label="Expected value">
				{ICR_FORMAT_OPTIONS.map((item) => (
					<option key={item.value} value={item.value} disabled={Boolean(unavailable(item.value)) && item.value !== value} title={item.value !== value ? unavailable(item.value) || undefined : undefined}>
						{item.label}
					</option>
				))}
			</select>
		</Field>
	);
}

export function ZoneInspector({
	zone,
	symbologies,
	onChange,
	onDelete,
	onSnap,
	snapping,
	onToggleLock,
	readOnly,
	instructions = "",
	onInstructions,
	drawingValue = null,
	onDrawValueBox,
	source,
}: {
	zone: Zone;
	symbologies: Record<string, string>;
	onChange: (patch: Partial<Zone> & { autoName?: boolean }, coalesce?: string) => void;
	onDelete: () => void;
	onSnap: () => void;
	snapping: boolean;
	onToggleLock: () => void;
	readOnly?: boolean;
	/** The template's instructions for every box read with AI (``handwritingInstructions``), shown on each such box. */
	instructions?: string;
	onInstructions?: (text: string) => void;
	/** The draft or template whose picture the read-once verdicts look at (ADR-061). */
	source?: SourceRef;
	/** The value whose own box is being drawn on the sheet (several values in a box set to AI), or null. */
	drawingValue?: number | null;
	/** Start drawing that value's box on the sheet (null: stop). */
	onDrawValueBox?: (index: number | null) => void;
}) {
	const { ai } = useApp();
	const outputs: ZoneOutput[] = zone.outputs ?? [{ name: zone.name, hint: "" }];
	const locked = Boolean(zone.locked);
	const engine = zone.engine ?? "gemini";
	// AI chosen without a key: the box is set to AI all the same, and the key is asked for here (owner, 1 November 2026).
	const [keyOpen, setKeyOpen] = useState(false);
	// Several values in a box set to AI: the offline reader reads them when each has its own box (owner, 8 November 2026).
	const boxCount = outputs.filter((output) => output.rect).length;
	const valueBoxes = outputs.length > 1 && boxCount === outputs.length;
	// Printed details (SilverZone, owner 11 November 2026): always read on this computer, never with AI; a sheet a
	// student wrote on gets 1 in the Correction column. The zone keeps its values, their boxes and labels here.
	const printed = zone.printed === true;
	const offlineUntilKey = outputs.length > 1 && !valueBoxes ? "this box is left blank when sheets are processed (it holds several values: draw a box for each value to read it offline)" : "processing reads this box offline, on this computer";
	const setOutput = (index: number, patch: Partial<ZoneOutput>) => onChange({ outputs: outputs.map((item, i) => (i === index ? withoutBlanks({ ...item, ...patch }) : item)) });
	// ADR-061: whether each printed value with its own box may be read once (CRATOR looks at its print in the picture).
	const readOnceVerdicts = useReadOnceVerdicts(zone, source);
	const addValue = () => {
		const added = { name: `${zone.name}_${outputs.length + 1}`, hint: "" };
		if (outputs.length === 1 && zone.charset) {
			// One value becomes two: the box's kind (and check) becomes the first value's own.
			const first = withoutBlanks({ ...outputs[0], charset: zone.charset, check: zone.check && hasForm(zone.charset) ? true : undefined });
			onChange({ outputs: [first, added], charset: undefined, check: undefined });
		} else onChange({ outputs: [...outputs, added] });
	};
	const removeValue = (index: number) => {
		const rest = outputs.filter((_, i) => i !== index);
		if (drawingValue !== null && drawingValue !== undefined) onDrawValueBox?.(null);
		if (rest.length !== 1) return onChange({ outputs: rest });
		// One value left: it is read from the whole box, with its kind and check as the box's.
		const only = rest[0];
		const kind = only.charset ?? zone.charset;
		const check = only.charset !== undefined ? only.check : zone.check;
		onChange({ outputs: [{ name: only.name, hint: only.hint ?? "" }], charset: kind, check: kind && hasForm(kind) && check ? true : undefined });
	};
	return (
		<div className="inspector-body">
			{readOnly ? <ReadOnlyNote /> : locked && <LockedNote onUnlock={onToggleLock} />}
			<div className="inspector-section">
				<Field label="Name" help={(zone as Zone & { autoName?: boolean }).autoName ? "Named automatically by position (left to right, top to bottom). Type a name to keep it fixed." : undefined}>
					<TextInput value={zone.name} onCommit={(name) => onChange({ name, autoName: false, ...(zone.kind === "handwriting" && outputs.length <= 1 ? { outputs: [{ name, hint: outputs[0]?.hint ?? "" }] } : {}) }, "name")} ariaLabel="Zone name" disabled={readOnly} />
				</Field>
				{zone.value && (
					<p className="small">
						Read on the reference sheet: <strong className="mono">{zone.value}</strong>
					</p>
				)}
				{(zone.kind === "barcode" || zone.kind === "qr") && <BubbleCheck square checked={zone.required !== false} onChange={(required) => onChange({ required })} label="Flag sheets where the code cannot be read" disabled={readOnly} />}
				{zone.kind === "icr" && <BubbleCheck square checked={Boolean(zone.required)} onChange={(required) => onChange({ required })} label="Flag when left blank" disabled={readOnly} />}
				{zone.kind === "icr" && (
					<div className="col gap-1">
						<BubbleCheck square checked={zone.same === true} onChange={(on) => onChange({ same: on ? true : undefined })} label="Same on every sheet" disabled={readOnly} />
						<span className="xsmall muted">For a value every student writes the same, such as the exam date or centre code. A sheet that reads what most sheets read is not flagged as unclear; one that reads something else is flagged.</span>
					</div>
				)}
				{(zone.kind === "icr" || zone.kind === "handwriting") && (
					<div className="col gap-1">
						<BubbleCheck square checked={zone.flagUnclear !== false} onChange={(on) => onChange({ flagUnclear: on ? undefined : false })} label="Flag unclear handwriting for review" disabled={readOnly} />
						<span className="xsmall muted">Off: the text is still read and saved, but an unsure reading does not send the sheet to review.</span>
					</div>
				)}
			</div>
			{zone.kind === "barcode" && (
				<div className="inspector-section">
					<Field label="Barcode type">
						<select className="select sm" value={zone.symbology ?? "any"} onChange={(event) => onChange({ symbology: event.target.value })} disabled={readOnly}>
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
							<NumberStepper value={zone.boxes ?? 1} onChange={(boxes) => onChange({ boxes })} min={1} max={60} ariaLabel="Boxes" disabled={readOnly} />
						</Field>
						<Field label="Characters">
							<select className="select sm" value={zone.charset ?? "digits"} onChange={(event) => onChange({ charset: event.target.value })} disabled={readOnly}>
								<option value="digits">Digits 0-9</option>
								<option value="letters">Capital letters</option>
								<option value="alnum">Letters and digits</option>
							</select>
						</Field>
					</div>
					<IcrFormatField zone={zone} onChange={onChange} readOnly={readOnly} />
					<p className="xsmall muted">Read offline on this computer, about 0.2 ms per character, so it never slows processing.</p>
				</div>
			)}
			{zone.kind === "handwriting" && (
				<div className="inspector-section">
					<Field
						label="Read with"
						help={
							printed
								? "Printed details are always read on this computer, never sent to AI."
								: engine === "gemini"
								? !ai.configured
									? (
										<>
											Set to AI, but this computer has no AI key yet: until a key is added, {offlineUntilKey}.{" "}
											<button type="button" className="link-button" onClick={() => setKeyOpen(true)} disabled={readOnly}>
												Add AI key
											</button>
										</>
									)
									: outputs.length > 1
										? valueBoxes
											? "Read with AI when sheets are processed. If Offline only is chosen on the Process screen, or unsure sheets are sent to AI, each value is first read offline from its own box."
											: "Read with AI when sheets are processed. If Offline only is chosen on the Process screen, this box is left blank (it holds several values): draw a box for each value to read it offline."
										: "Read with AI when sheets are processed. If Offline only is chosen on the Process screen, it is read offline."
								: "Read on this computer when sheets are processed; never sent to AI, whatever is chosen on the Process screen."
						}
					>
						<Segmented
							size="sm"
							value={engine}
							disabled={readOnly || printed}
							onChange={(next) => {
								onChange(
									next === "local"
										? { engine: next, ...(zone.charset && TEXT_KINDS.some((kind) => kind.value === zone.charset) ? { charset: zone.charset, check: zone.check && hasForm(zone.charset) ? true : undefined } : kindPatch(guessTextKind(zone.name))), outputs: [{ name: zone.name, hint: outputs[0]?.hint ?? "" }] }
										: { engine: next, outputs: outputs.map(({ name, hint }) => ({ name, hint })) },
								);
								if (next === "gemini" && !ai.configured) setKeyOpen(true);
							}}
							options={[
								{
									value: "local",
									label: "Offline (on this computer)",
									tip: "Offline (on this computer)",
									tipDesc: "Free, and nothing leaves this computer: this box is never sent to AI. One value per box: draw one zone for each value.",
									disabledReason: outputs.length > 1 && engine !== "local" ? "This box holds several values: keep it set to AI. With a box drawn for each value, Offline only and “Send unsure sheets to AI” read them on this computer first." : undefined,
								},
								{
									value: "gemini",
									label: "AI (most accurate)",
									tip: "AI (most accurate)",
									tipDesc: ai.configured
										? "Best on messy writing, and can read several values from one box. Read with AI when sheets are processed, unless Offline only is chosen on the Process screen."
										: "Best on messy writing, and can read several values from one box. This computer has no AI key yet: choosing AI asks for one.",
								},
							]}
						/>
					</Field>
					{outputs.length <= 1 && (
						<TextKindField
							kind={zone.charset ?? "text"}
							check={zone.check === true}
							onChange={(patch) => onChange(patch)}
							readOnly={readOnly}
							help={
								engine === "local"
									? "Limits what the reader may return, which removes most misreads (an O in a mobile number is read as 0)."
									: "How the offline reader reads this box (Offline only, or unsure sheets sent to AI), and what the check below expects of every reading, AI's too."
							}
						/>
					)}
					{outputs.length <= 1 && <NotReadChoice output={outputs[0]} onChange={(patch) => setOutput(0, patch)} readOnly={readOnly} />}
					{engine === "local" && !printed ? (
						<p className="xsmall muted">
							Read on this computer, about 20 ms per box, in separate processes so bubble reading keeps its speed. Offline reading gives one value per box, in the column <strong>{zone.name}</strong>: draw one zone for each value (name, mobile, e-mail…). Unclear text is flagged for review.
						</p>
					) : (
					<>
					<Field label="Values in this box" help={printed ? "One column per value, each read on this computer from its own box." : `AI returns one column per value. Custom instructions tell AI how to read that value (optional).${outputs.length > 1 ? " Give each value its own box so the offline reader can read it too; AI always reads the whole box." : ""}`}>
						<div className="col gap-2">
							{outputs.map((output, index) => (
								<div key={index} className="ai-value">
									<div className="row gap-1">
										<TextInput value={output.name} placeholder="Field name" onCommit={(name) => onChange({ outputs: renameHint(outputs.map((item, i) => (i === index ? { ...item, name } : item)), output.name, name), autoName: false }, `output-${index}`)} ariaLabel="Field name" disabled={readOnly} />
										{outputs.length > 1 && (
											<button type="button" className="icon-btn sm" aria-label="Remove value" data-tip="Remove value" onClick={() => removeValue(index)} disabled={readOnly}>
												<Trash size={13} />
											</button>
										)}
									</div>
									{outputs.length > 1 && (
										<ValueReading
											output={output}
											zone={zone}
											drawing={drawingValue === index}
											onChange={(patch) => setOutput(index, patch)}
											onDraw={onDrawValueBox ? () => onDrawValueBox(drawingValue === index ? null : index) : undefined}
											readOnly={readOnly || locked}
										/>
									)}
									{!printed && <TextArea value={output.hint ?? ""} placeholder="Custom instructions" rows={1} maxLength={HINT_LIMIT} className="ai-instructions" onCommit={(hint) => onChange({ outputs: outputs.map((item, i) => (i === index ? { ...item, hint } : item)) }, `hint-${index}`)} ariaLabel={`Custom instructions for ${output.name}`} disabled={readOnly} />}
									{outputs.length > 1 && <NotReadChoice output={output} onChange={(patch) => setOutput(index, patch)} readOnly={readOnly} />}
									{printed && output.rect && <ReadOnceChoice output={output} verdict={readOnceVerdicts[output.name]} onChange={(patch) => setOutput(index, patch)} readOnly={readOnly} />}
									{printed && output.rect && (
										<TextInput
											value={output.label ?? ""}
											placeholder="Printed label to leave out, e.g. Parent:"
											onCommit={(label) => setOutput(index, { label: label.trim() ? label.trim().slice(0, 40) : undefined })}
											ariaLabel={`Printed label to leave out of ${output.name}`}
											disabled={readOnly}
										/>
									)}
								</div>
							))}
							<Button size="sm" variant="ghost" onClick={addValue} disabled={readOnly}>
								Add value
							</Button>
						</div>
					</Field>
					{outputs.length > 1 && (
						<p className="xsmall muted" data-value-boxes={boxCount}>
							{valueBoxes && printed
								? "Each value has its own box, read on this computer."
								: valueBoxes
								? "Each value has its own box. Offline only and “Send unsure sheets to AI” read each box on this computer; AI reads the whole box, so it also sees writing that ran past a value's box (an e-mail address that did not fit)."
								: `Boxes drawn: ${boxCount} of ${outputs.length}. Draw a box for each value so the offline reader can read this box; until then Offline only leaves it blank.`}
						</p>
					)}
					{valueBoxes && (
						<div className="col gap-1">
							<BubbleCheck
								square
								checked={printed}
								onChange={(on) => onChange(on ? { printed: true, engine: "local" } : { printed: undefined, ignore: undefined, engine: "gemini" })}
								label="Printed details: check for corrections"
								disabled={readOnly}
							/>
							<p className="xsmall muted">
								{printed
									? "The values are printed on the sheet (a name, a class). They are read on this computer, never with AI. A sheet a student wrote on (pen or pencil, beside, above or below a value) gets 1 in the Correction column of the result files, for the team to check."
									: "Tick when these values are printed on the sheet and students may correct them by hand."}
							</p>
						</div>
					)}
					{!printed && <Field
						label="Instructions for every AI box"
						help="Saved with the template and shown on each handwriting box set to AI. Sent once in each sheet's request, beside each value's own instructions: no extra request, only a few words of text."
					>
						<TextArea value={instructions} placeholder="e.g. Names are written in capital letters." rows={1} maxLength={INSTRUCTIONS_LIMIT} className="ai-instructions" onCommit={(text) => onInstructions?.(text)} ariaLabel="Instructions for every AI box" disabled={readOnly || !onInstructions} />
					</Field>}
					</>
					)}
				</div>
			)}
			<div className="inspector-section">
				<h4>Position</h4>
				<div className="grid-2">
					{(["X", "Y", "Width", "Height"] as const).map((label, index) => (
						<Field key={label} label={label}>
							<NumberStepper value={zone.rect[index]} onChange={(value) => onChange({ rect: zone.rect.map((item, i) => (i === index ? value : item)) as Zone["rect"] })} min={index < 2 ? -9999 : 4} max={9999} ariaLabel={label} disabled={locked || readOnly} />
						</Field>
					))}
				</div>
				<p className="xsmall muted">Zones are cut from the original scan, so they may also sit outside the marker frame.</p>
			</div>
			<div className="inspector-actions">
				{(zone.kind === "barcode" || zone.kind === "qr" || zone.kind === "icr") && (
					<Button size="sm" icon={<ArrowsClockwise size={14} />} onClick={onSnap} loading={snapping} disabled={snapping || readOnly} data-tip={zone.kind === "icr" ? "Detect boxes" : "Read code"} data-tip-desc={zone.kind === "icr" ? "Finds the printed boxes in this zone and counts them." : "Reads the code in this zone on the reference sheet and fits the zone to it."}>
						{zone.kind === "icr" ? "Detect boxes" : "Read code"}
					</Button>
				)}
				<Button size="sm" icon={locked ? <LockSimpleOpen size={14} /> : <Lock size={14} />} onClick={onToggleLock} disabled={readOnly} data-tip={locked ? "Unlock" : "Lock in place"} data-tip-key="Ctrl+/">
					{locked ? "Unlock" : "Lock"}
				</Button>
				<Button size="sm" variant="danger" icon={<Trash size={14} />} onClick={onDelete} disabled={locked || readOnly} data-tip="Delete" data-tip-key="Del">
					Delete
				</Button>
			</div>
			{zone.kind === "handwriting" && (
				<AiKeyDialog open={keyOpen} onClose={() => setKeyOpen(false)} title="Add an AI key to read this box with AI" description="The box is set to AI in this template (save the template as usual).">
					<p className="small secondary-text">Until a key is added, {offlineUntilKey}. Nothing is lost by adding the key later, in Settings or here.</p>
				</AiKeyDialog>
			)}
		</div>
	);
}

/** The value without keys set to undefined (a removed box, kind or check), so the saved template has none. */
function withoutBlanks(output: ZoneOutput): ZoneOutput {
	return Object.fromEntries(Object.entries(output).filter(([, value]) => value !== undefined)) as ZoneOutput;
}

/** Kind of text, and its check when the kind has a form (an e-mail address, a mobile number). */
function TextKindField({ kind, check, onChange, readOnly, help, compact }: { kind: string; check: boolean; onChange: (patch: { charset: string; check: true | undefined }) => void; readOnly?: boolean; help: string; compact?: boolean }) {
	const form = CHECKED_KINDS[kind];
	const select = (
		<select className="select sm" value={kind} onChange={(event) => onChange(kindPatch(event.target.value))} disabled={readOnly} aria-label="Kind of text">
			{TEXT_KINDS.map((item) => (
				<option key={item.value} value={item.value}>
					{item.label}
				</option>
			))}
		</select>
	);
	return (
		<div className="col gap-1">
			{compact ? select : <Field label="Kind of text" help={help}>{select}</Field>}
			{form && (
				<div className="col gap-1">
					<BubbleCheck square checked={check} onChange={(on) => onChange({ charset: kind, check: on ? true : undefined })} label={form.label} disabled={readOnly} />
					{!compact && <span className="xsmall muted">{form.help}</span>}
				</div>
			)}
		</div>
	);
}

/** One of several values in a box set to AI: its kind of text and check, and its own box for the offline reader. */
function ValueReading({ output, zone, drawing, onChange, onDraw, readOnly }: { output: ZoneOutput; zone: Zone; drawing: boolean; onChange: (patch: Partial<ZoneOutput>) => void; onDraw?: () => void; readOnly?: boolean }) {
	const kind = output.charset ?? zone.charset ?? "text";
	const check = output.charset !== undefined ? output.check === true : zone.check === true && hasForm(kind);
	return (
		<div className="col gap-1 value-reading">
			<TextKindField kind={kind} check={check} compact readOnly={readOnly} help="" onChange={(patch) => onChange(patch)} />
			{canTakeHint(zone, output) && <HintFromField zone={zone} output={output} onChange={onChange} readOnly={readOnly} />}
			<div className="row gap-1 value-box-row">
				<span className={`xsmall ${output.rect ? "secondary-text" : "muted"}`}>{drawing ? "Drag on the sheet inside this box. Esc cancels." : output.rect ? "Has its own box" : "No box of its own yet"}</span>
				<span className="grow" />
				{onDraw && (
					<Button size="sm" variant={drawing ? "primary" : "ghost"} onClick={onDraw} disabled={readOnly} data-tip={drawing ? "Stop drawing" : output.rect ? "Draw this value's box again" : "Draw the part of the box where this value is written"}>
						{drawing ? "Cancel" : output.rect ? "Redraw box" : "Draw its box"}
					</Button>
				)}
				{output.rect && !drawing && (
					<button type="button" className="icon-btn sm" aria-label="Remove its box" data-tip="Remove its box" onClick={() => onChange({ rect: undefined })} disabled={readOnly}>
						<Trash size={13} />
					</button>
				)}
			</div>
		</div>
	);
}

/** Description box that applies while typing (like TextInput) without resetting the caret. */
function TextArea({ value, onCommit, ariaLabel, disabled, placeholder, rows = 3, maxLength, className = "" }: { value: string; onCommit: (value: string) => void; ariaLabel?: string; disabled?: boolean; placeholder?: string; rows?: number; maxLength?: number; className?: string }) {
	const [draft, setDraft] = useState(value);
	const timer = useRef<number | undefined>(undefined);
	const typing = useRef(false);
	useEffect(() => {
		if (!typing.current) setDraft(value);
	}, [value]);
	useEffect(() => () => window.clearTimeout(timer.current), []);
	return (
		<textarea
			className={`textarea ${className}`}
			value={draft}
			rows={rows}
			placeholder={placeholder}
			maxLength={maxLength}
			aria-label={ariaLabel}
			disabled={disabled}
			onFocus={() => (typing.current = true)}
			onChange={(event) => {
				const text = event.target.value;
				setDraft(text);
				window.clearTimeout(timer.current);
				timer.current = window.setTimeout(() => text !== value && onCommit(text), 400);
			}}
			onBlur={() => {
				typing.current = false;
				window.clearTimeout(timer.current);
				if (draft !== value) onCommit(draft);
			}}
		/>
	);
}

export function TemplateSettings({ document, onChange, readOnly }: { document: TemplateDocument; onChange: (patch: Partial<TemplateDocument["crator"]>, coalesce?: string) => void; readOnly?: boolean }) {
	const meta = document.crator;
	const marker = document.preProcessors.find((item) => item.name === "CropOnMarkers");
	const margin = meta.review?.lowConfidenceMargin ?? TEMPLATE_DEFAULTS.lowConfidenceMargin;
	const lightMarks = lightMarksLevel(meta.review?.lightMarks);
	const second = secondMark(meta.review?.secondMark);
	const readingIsDefault = margin === TEMPLATE_DEFAULTS.lowConfidenceMargin
		&& lightMarks === TEMPLATE_DEFAULTS.lightMarks && second === TEMPLATE_DEFAULTS.secondMark;
	const readingDefaults = withSecondMark(
		withLightMarks({ ...(meta.review ?? {}), lowConfidenceMargin: TEMPLATE_DEFAULTS.lowConfidenceMargin }, DEFAULT_LIGHT_MARKS),
		DEFAULT_SECOND_MARK,
	);
	return (
		<div className="inspector-body">
			{readOnly && <ReadOnlyNote />}
			<div className="inspector-section">
				<Field label="Template name">
					<TextInput value={meta.name} onCommit={(name) => onChange({ name }, "name")} ariaLabel="Template name" disabled={readOnly} />
				</Field>
				<Field label="Description">
					<TextArea value={meta.description ?? ""} onCommit={(description) => onChange({ description }, "description")} ariaLabel="Description" disabled={readOnly} />
				</Field>
			</div>
			<div className="inspector-section">
				<h4>Reading</h4>
				<p className="small secondary-text">
					Frame {document.pageDimensions[0]} × {document.pageDimensions[1]} px · {marker ? `aligned by corner markers (ratio ${marker.options.sheetToMarkerWidthRatio})` : document.preProcessors.length ? document.preProcessors.map((item) => item.name).join(", ") : "no alignment"}
				</p>
				<ReadingSettings
					light={lightMarks} second={second} disabled={readOnly} disabledReason={READ_ONLY_REASON}
					onLightChange={(level) => onChange({ review: withLightMarks(meta.review, level) })}
					onSecondChange={(value) => onChange({ review: withSecondMark(meta.review, value) })}
					actions={<DefaultsButton
						isDefault={readingIsDefault} onClick={() => onChange({ review: readingDefaults })}
						disabled={readOnly} disabledReason={READ_ONLY_REASON} what="the reading settings"
					/>}
				/>
				<Field
					label="Unclear-mark sensitivity"
					help={`${UNCLEAR_MARK_HELP} Default ${TEMPLATE_DEFAULTS.lowConfidenceMargin}.${second === "decide" ? " With Decide: used for roll numbers and other codes, and for the standard reading (Intelligence off)." : ""}`}
				>
					<NumberStepper value={margin} onChange={(lowConfidenceMargin) => lowConfidenceMargin !== margin && onChange({ review: { ...(meta.review ?? {}), lowConfidenceMargin } })} min={0} max={40} ariaLabel="Unclear-mark sensitivity" disabled={readOnly} />
				</Field>
			</div>
		</div>
	);
}

/** Several items selected: arrange them, lock them, or delete them together. */
export function MultiInspector({
	count,
	summary,
	movable,
	allLocked,
	onAlign,
	onDistribute,
	onMatch,
	onToggleLock,
	onDuplicate,
	onDelete,
	readOnly,
}: {
	count: number;
	summary: string;
	movable: number;
	allLocked: boolean;
	onAlign: (edge: AlignEdge) => void;
	onDistribute: (axis: "x" | "y") => void;
	onMatch: (dimension: "width" | "height") => void;
	onToggleLock: () => void;
	onDuplicate: () => void;
	onDelete: () => void;
	readOnly?: boolean;
}) {
	return (
		<div className="inspector-body">
			{readOnly && <ReadOnlyNote />}
			<div className="inspector-section">
				<p className="small secondary-text">{summary}</p>
				{movable < count && <p className="xsmall muted">{count - movable} locked item{count - movable === 1 ? "" : "s"} stay in place.</p>}
			</div>
			<div className="inspector-section">
				<h4>Align</h4>
				<div className="align-grid">
					{ALIGN_COMMANDS.map((command) => (
						<IconButton key={command.edge} label={command.label} data-tip-key={command.keys} onClick={() => onAlign(command.edge)} disabled={readOnly || movable < 2}>
							{command.icon}
						</IconButton>
					))}
				</div>
				<h4>Spacing and size</h4>
				<div className="row wrap gap-2">
					<IconButton label="Distribute horizontally" data-tip-key="Alt+Shift+H" data-tip-desc="Equal gaps between the items, left to right (three or more)." onClick={() => onDistribute("x")} disabled={readOnly || movable < 3}>
						<ArrowsHorizontal size={16} />
					</IconButton>
					<IconButton label="Distribute vertically" data-tip-key="Alt+Shift+V" data-tip-desc="Equal gaps between the items, top to bottom (three or more)." onClick={() => onDistribute("y")} disabled={readOnly || movable < 3}>
						<ArrowsVertical size={16} />
					</IconButton>
					<IconButton label="Match widths" data-tip-desc="Gives every item the width of the first one selected." onClick={() => onMatch("width")} disabled={readOnly || movable < 2}>
						<ArrowsOutLineHorizontal size={16} />
					</IconButton>
					<IconButton label="Match heights" data-tip-desc="Gives every item the height of the first one selected." onClick={() => onMatch("height")} disabled={readOnly || movable < 2}>
						<ArrowsOutLineVertical size={16} />
					</IconButton>
				</div>
			</div>
			<div className="inspector-actions">
				<Button size="sm" icon={allLocked ? <LockSimpleOpen size={14} /> : <Lock size={14} />} onClick={onToggleLock} disabled={readOnly} data-tip={allLocked ? "Unlock all" : "Lock all in place"} data-tip-key="Ctrl+/">
					{allLocked ? "Unlock all" : "Lock all"}
				</Button>
				<Button size="sm" icon={<Copy size={14} />} onClick={onDuplicate} disabled={readOnly} data-tip="Duplicate" data-tip-key="Ctrl+D">
					Duplicate
				</Button>
				<Button size="sm" variant="danger" icon={<Trash size={14} />} onClick={onDelete} disabled={readOnly || movable === 0} data-tip="Delete" data-tip-key="Del">
					Delete {movable < count ? `${movable} unlocked` : count}
				</Button>
			</div>
		</div>
	);
}
