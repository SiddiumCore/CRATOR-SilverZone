import { ReactNode, useEffect, useRef, useState } from "react";
import {
	ArrowLineDown,
	ArrowLineUp,
	ArrowsHorizontal,
	ArrowsInCardinal,
	ArrowsOutLineHorizontal,
	ArrowsOutLineVertical,
	ArrowsVertical,
	CheckCircle,
	Columns,
	Copy,
	File,
	Lock,
	LockSimpleOpen,
	Rows,
	TextAlignCenter,
	TextAlignLeft,
	TextAlignRight,
	TextB,
	TextItalic,
	Trash,
	UploadSimple,
	Warning,
	WarningCircle,
} from "@phosphor-icons/react";
import { errorMessage } from "../api/http";
import { designAssetUrl, uploadDesignAsset, type CodeSource, type Design, type DesignElement, type DesignSchema, type ElementType, type LayoutElement, type LintItem } from "../api/design";
import { ALIGN_COMMANDS, LockedNote, type AlignEdge } from "../editor/Inspector";
import { useApp } from "../lib/store";
import { AiKeyDialog } from "../components/AiKey";
import { BubbleCheck, Button, DefaultsButton, IconButton, Segmented, Spinner, Switch } from "../ui";
import { LayerRow } from "../ui/workspace";
import { elementName, TypeIcon, typeLabel } from "./catalog";
import { ChipsField, ColorField, insertAtCaret, NumField, Row, Section, SelectInput, StepperField, Tabs, TextArea, TextInput } from "./controls";
import { bool, BUBBLE_TYPES, isLocked, list, MARKER_MIN, markersAreDefault, MCQ_TYPES, num, pageIsDefault, prop, serialText, sourceOf, str, themeIsDefault } from "./model";
import { refreshAsset, useAsset } from "./SheetArt";
import { CHECKED_KINDS, guessTextKind, kindPatch, TEXT_KINDS } from "../lib/textKinds";

export type ElementTab = "content" | "layout" | "data";
/** `coalesce` merges a run of edits to one control (a typing visit, stepper clicks) into one undo step. */
type Change = (patch: Partial<DesignElement>, coalesce?: string) => void;

const OPTION_PRESETS = [
	{ label: "A–D", values: ["A", "B", "C", "D"] },
	{ label: "A–E", values: ["A", "B", "C", "D", "E"] },
	{ label: "1–4", values: ["1", "2", "3", "4"] },
	{ label: "1–5", values: ["1", "2", "3", "4", "5"] },
	{ label: "T F", values: ["T", "F"] },
	{ label: "Y N", values: ["Y", "N"] },
];
const DIGIT_PRESET = [{ label: "0–9", values: ["0", "1", "2", "3", "4", "5", "6", "7", "8", "9"] }];
const CHOICE_PRESETS = [
	{ label: "M F Other", values: ["M", "F", "Other"] },
	{ label: "A–D", values: ["A", "B", "C", "D"] },
	{ label: "Yes No", values: ["Yes", "No"] },
];
const ROLE_OPTIONS: Array<{ value: string; label: string }> = [
	{ value: "question", label: "Question (scored)" },
	{ value: "identity", label: "Candidate identity" },
	{ value: "set", label: "Set / booklet code" },
	{ value: "info", label: "Other information" },
];
const DATE_FORMATS = ["DDMMYYYY", "DDMMYY", "MMDDYYYY", "MMDDYY", "YYYYMMDD", "YYMMDD"];
const FONTS = [
	{ value: "Helvetica", label: "Helvetica (sans serif)" },
	{ value: "Times-Roman", label: "Times (serif)" },
	{ value: "Courier", label: "Courier (monospace)" },
];
const PAPER_LIMITS = { min: "At least 50 mm", max: "At most 1200 mm" };

export function tabsFor(type: ElementType): ElementTab[] {
	if (["text", "instructions", "image", "line", "box"].includes(type)) return ["content", "layout"];
	return ["content", "layout", "data"];
}

const TAB_LABEL: Record<ElementTab, string> = { content: "Content", layout: "Layout", data: "Data" };

// =============================================================== element

export function ElementInspector({
	el,
	schema,
	layoutEl,
	issues,
	tab,
	onTab,
	onChange,
	onDuplicate,
	onDelete,
	onFront,
	onBack,
	onToggleLock,
	isDefault,
	onDefaults,
	keptText,
	knownColumns,
	focus,
	outside = false,
	onMoveInside,
	keptInside = false,
}: {
	el: DesignElement;
	schema: DesignSchema;
	layoutEl: LayoutElement | undefined;
	issues: LintItem[];
	tab: ElementTab;
	onTab: (tab: ElementTab) => void;
	onChange: Change;
	onDuplicate: () => void;
	onDelete: () => void;
	onFront: () => void;
	onBack: () => void;
	onToggleLock: () => void;
	isDefault: boolean;
	onDefaults: () => void;
	/** What "Use defaults" keeps, as one sentence. */
	keptText: string;
	knownColumns: string[];
	focus: { id: string; nonce: number } | null;
	/** The element sits outside the area its kind may use, or on a marker's clear square. */
	outside?: boolean;
	onMoveInside?: () => void;
	/** A typed position or size was just kept inside the corner markers. */
	keptInside?: boolean;
}) {
	const tabs = tabsFor(el.type);
	const active = tabs.includes(tab) ? tab : "content";
	const errors = issues.filter((item) => item.level === "error");
	const warnings = issues.filter((item) => item.level === "warning");
	const locked = isLocked(el);
	const name = elementName(el, schema);
	const fix = outside && onMoveInside ? <MoveInsideButton locked={locked} onClick={onMoveInside} /> : null;
	return (
		<div className="dz-inspector-body">
			<div className="dz-el-head">
				<span className="dz-el-icon" aria-hidden>
					<TypeIcon type={el.type} size={18} />
				</span>
				<div className="col grow" style={{ gap: 0, minWidth: 0 }}>
					<h3 className="truncate" data-tip={name.length > 22 ? name : undefined} data-tip-side="bottom">
						{name}
					</h3>
					<span className="xsmall muted truncate">
						{typeLabel(el.type)} · <span className="mono">{el.id}</span>
					</span>
				</div>
				<DefaultsButton isDefault={isDefault} onClick={onDefaults} what={`this element's style and options (${keptText.replace(/\.$/, "").toLowerCase()})`} />
			</div>
			{locked && <LockedNote onUnlock={onToggleLock} />}
			{(errors.length > 0 || warnings.length > 0 || fix) && (
				<ul className="dz-el-issues">
					{[...errors, ...warnings].slice(0, 4).map((item, index) => (
						<li key={index} className={item.level}>
							{item.level === "error" ? <WarningCircle size={14} weight="fill" /> : <Warning size={14} weight="fill" />}
							<span>{item.message}</span>
						</li>
					))}
					{errors.length + warnings.length > 4 && <li className="more">+{errors.length + warnings.length - 4} more in Issues</li>}
					{fix && <li className="fix">{fix}</li>}
				</ul>
			)}
			<div className="dz-el-tabs">
				<Tabs variant="pill" ariaLabel="Element properties" value={active} onChange={onTab} tabs={tabs.map((value) => ({ value, label: TAB_LABEL[value] }))} />
			</div>
			<div className="dz-tab-panel" role="tabpanel" key={`${el.id}-${active}`}>
				{active === "content" && <ContentTab el={el} schema={schema} onChange={onChange} knownColumns={knownColumns} focus={focus} />}
				{active === "layout" && <LayoutTab el={el} schema={schema} onChange={onChange} layoutEl={layoutEl} keptInside={keptInside} />}
				{active === "data" && <DataTab el={el} schema={schema} onChange={onChange} layoutEl={layoutEl} knownColumns={knownColumns} focus={focus} />}
			</div>
			<div className="dz-actions">
				<Button size="sm" icon={locked ? <LockSimpleOpen size={14} /> : <Lock size={14} />} onClick={onToggleLock} data-tip={locked ? "Unlock" : "Lock in place"} data-tip-key="Ctrl+/" data-tip-desc={locked ? "Allow moving and resizing again." : "Keeps it from moving or resizing; clicks on the page pass through it to the elements beneath."}>
					{locked ? "Unlock" : "Lock"}
				</Button>
				<span className="dz-actions-icons">
					<IconButton label="Duplicate" size="sm" data-tip-key="Ctrl+D" onClick={onDuplicate}>
						<Copy size={15} />
					</IconButton>
					<IconButton label="Bring to front" size="sm" data-tip-key="Ctrl+]" onClick={onFront}>
						<ArrowLineUp size={15} />
					</IconButton>
					<IconButton label="Send to back" size="sm" data-tip-key="Ctrl+[" onClick={onBack}>
						<ArrowLineDown size={15} />
					</IconButton>
				</span>
				<Button size="sm" variant="danger" className="dz-actions-end" icon={<Trash size={14} />} onClick={onDelete} disabled={locked} data-tip={locked ? "Unlock to delete" : "Delete"} data-tip-key="Del">
					Delete
				</Button>
			</div>
		</div>
	);
}

// --------------------------------------------------------------- shared

const MOVE_INSIDE_TIP = "Moves it the shortest way back in: bubbles, codes and read boxes inside the dashed frame, anything else inside the markers' outer edges, clear of the marker squares.";

/** One-click fix for an element outside the corner markers' area (inspector and Issues). */
function MoveInsideButton({ locked, onClick, label = "Move inside the markers", tipDesc = MOVE_INSIDE_TIP }: { locked: boolean; onClick: () => void; label?: string; tipDesc?: string }) {
	return (
		<Button size="sm" icon={<ArrowsInCardinal size={14} />} onClick={onClick} disabled={locked} data-tip={locked ? "Unlock to move" : label} data-tip-desc={locked ? "Locked elements stay where they are." : tipDesc}>
			{label}
		</Button>
	);
}

function useFocusRequest(focus: { id: string; nonce: number } | null, el: DesignElement) {
	const ref = useRef<HTMLInputElement & HTMLTextAreaElement>(null);
	const seen = useRef<number>(-1);
	useEffect(() => {
		if (!focus || focus.id !== el.id || focus.nonce === seen.current) return;
		seen.current = focus.nonce;
		const node = ref.current;
		if (node) {
			node.focus();
			node.select?.();
		}
	}, [focus, el.id]);
	return ref;
}

function Heading({ el, onChange }: { el: DesignElement; onChange: Change }) {
	return (
		<Row label="Heading" help="Printed above the element. Leave empty for none.">
			<TextInput value={el.title ?? ""} onCommit={(title, session) => onChange({ title }, session)} placeholder="None" ariaLabel="Heading" maxLength={120} />
		</Row>
	);
}

function Toggle({ el, schema, field, label, description, onChange }: { el: DesignElement; schema: DesignSchema; field: string; label: string; description?: string; onChange: Change }) {
	return <Switch checked={bool(el, schema, field)} onChange={(value) => onChange({ [field]: value })} label={label} description={description} />;
}

function Count({ el, schema, field, label, min = 1, max = 2000, onChange, help }: { el: DesignElement; schema: DesignSchema; field: string; label: string; min?: number; max?: number; onChange: Change; help?: ReactNode }) {
	return (
		<Row label={label} help={help}>
			<StepperField value={num(el, schema, field, min)} onCommit={(value, session) => onChange({ [field]: value }, session ?? `${el.id}:${field}`)} min={min} max={max} ariaLabel={label} />
		</Row>
	);
}

function Mm({ el, schema, field, label, onChange, min = 0, max = 2000, step = 0.5, unit = "mm", fallback = 0, decimals = 2, disabled, ariaLabel }: { el: DesignElement; schema: DesignSchema; field: string; label: string; onChange: Change; min?: number; max?: number; step?: number; unit?: string; fallback?: number; decimals?: number; disabled?: boolean; ariaLabel?: string }) {
	return (
		<NumField
			label={label}
			value={num(el, schema, field, fallback)}
			onCommit={(value, session) => onChange({ [field]: value }, session ?? `${el.id}:${field}`)}
			min={min}
			max={max}
			step={step}
			unit={unit}
			decimals={decimals}
			ariaLabel={ariaLabel ?? label}
			disabled={disabled}
			limitNote={{ min: `At least ${min} ${unit}`.trim(), max: `At most ${max} ${unit}`.trim() }}
		/>
	);
}

function ColumnSuggestions({ id, columns }: { id: string; columns: string[] }) {
	return (
		<datalist id={id}>
			{columns.map((column) => (
				<option key={column} value={column} />
			))}
		</datalist>
	);
}

// --------------------------------------------------------------- content

function ContentTab({ el, schema, onChange, knownColumns, focus }: { el: DesignElement; schema: DesignSchema; onChange: Change; knownColumns: string[]; focus: { id: string; nonce: number } | null }) {
	const textRef = useFocusRequest(focus, el);
	const type = el.type;

	if (MCQ_TYPES.includes(type)) {
		const rowLabels = list(el, schema, "rowLabels");
		const headers = list(el, schema, "optionHeaders");
		return (
			<>
				<Section>
					<Heading el={el} onChange={onChange} />
					<div className="grid-2">
						<Count el={el} schema={schema} field="questions" label="Questions" onChange={onChange} />
						<Count el={el} schema={schema} field="start" label="First number" min={0} max={100000} onChange={onChange} />
					</div>
					<Row label="Options">
						<ChipsField values={list(el, schema, "options")} onChange={(options) => onChange({ options, optionHeaders: null })} ariaLabel="Options" presets={type === "integer" ? DIGIT_PRESET : OPTION_PRESETS} />
					</Row>
				</Section>
				<Section title="Arrangement">
					<div className="grid-2">
						<Count el={el} schema={schema} field="columns" label="Blocks across" max={40} onChange={onChange} />
						<Row label="Rows per block">
							<NumField
								label="#"
								unit=""
								step={1}
								decimals={0}
								min={0}
								max={2000}
								value={prop(el, schema, "rowsPerBlock") ? num(el, schema, "rowsPerBlock") : null}
								placeholder="Auto"
								onCommit={(value, session) => onChange({ rowsPerBlock: value > 0 ? value : null }, session)}
								ariaLabel="Rows per block"
							/>
						</Row>
					</div>
					<div className="dz-toggles">
						<Toggle el={el} schema={schema} field="frame" label="Frame and heading band" onChange={onChange} />
						<Toggle el={el} schema={schema} field="numbering" label="Question numbers" onChange={onChange} />
						<Toggle el={el} schema={schema} field="header" label="Option letters above columns" onChange={onChange} />
						<Toggle el={el} schema={schema} field="zebra" label="Shade every other group of 5" onChange={onChange} />
					</div>
				</Section>
				<Section title="Statements (surveys)">
					<Row label="Text beside each question" help="One line per question. Leave empty for plain numbered rows.">
						<TextArea value={rowLabels.join("\n")} rows={3} onCommit={(text, session) => onChange({ rowLabels: text.trim() ? text.split("\n").map((line) => line.trim()) : null }, session)} ariaLabel="Statements" placeholder="The staff were helpful…" />
					</Row>
					{rowLabels.length > 0 && <Mm el={el} schema={schema} field="labelWidth" label="Text width" onChange={onChange} fallback={70} max={400} />}
					<Row label="Column headings" help="Optional words above each option, comma separated (e.g. Agree, Neutral).">
						<TextInput
							value={headers.join(", ")}
							onCommit={(text, session) => {
								const parts = text.split(",").map((part) => part.trim());
								onChange({ optionHeaders: text.trim() ? parts : null }, session);
							}}
							placeholder="None"
							ariaLabel="Column headings"
						/>
					</Row>
				</Section>
			</>
		);
	}

	if (type === "matrix") {
		return (
			<>
				<Section>
					<Heading el={el} onChange={onChange} />
					<div className="grid-2">
						<Count el={el} schema={schema} field="questions" label="Questions" max={200} onChange={onChange} />
						<Count el={el} schema={schema} field="start" label="First number" min={0} max={100000} onChange={onChange} />
					</div>
					<Row label="Row labels">
						<ChipsField values={list(el, schema, "rows")} onChange={(rows) => onChange({ rows })} ariaLabel="Row labels" />
					</Row>
					<Row label="Column labels">
						<ChipsField values={list(el, schema, "cols")} onChange={(cols) => onChange({ cols })} ariaLabel="Column labels" />
					</Row>
				</Section>
				<Section title="Arrangement">
					<Count el={el} schema={schema} field="columns" label="Questions across" max={40} onChange={onChange} />
					<Toggle el={el} schema={schema} field="frame" label="Frame and heading band" onChange={onChange} />
				</Section>
			</>
		);
	}

	if (type === "numeric") {
		const before = num(el, schema, "before", 2);
		const after = num(el, schema, "after", 2);
		const sign = bool(el, schema, "sign");
		return (
			<>
				<Section>
					<Heading el={el} onChange={onChange} />
					<div className="grid-2">
						<Count el={el} schema={schema} field="questions" label="Questions" max={200} onChange={onChange} />
						<Count el={el} schema={schema} field="start" label="First number" min={0} max={100000} onChange={onChange} />
					</div>
				</Section>
				<Section title="Answer format" aside={<span className="xsmall muted mono">{`${sign ? "±" : ""}${"9".repeat(before)}${after ? "." + "9".repeat(after) : ""}`}</span>}>
					<div className="grid-2">
						<Count el={el} schema={schema} field="before" label="Digits before point" min={after === 0 ? 1 : 0} max={12} onChange={onChange} />
						<Count el={el} schema={schema} field="after" label="Digits after point" min={before === 0 ? 1 : 0} max={12} onChange={onChange} />
					</div>
					<div className="dz-toggles">
						<Toggle el={el} schema={schema} field="sign" label="Plus / minus column" onChange={onChange} />
						<Toggle el={el} schema={schema} field="writeIn" label="Write-in boxes" onChange={onChange} />
						<Toggle el={el} schema={schema} field="frame" label="Frame and heading band" onChange={onChange} />
					</div>
				</Section>
				<Section title="Arrangement">
					<Row label="Answers per row">
						<StepperField value={prop(el, schema, "columns") ? num(el, schema, "columns") : num(el, schema, "questions", 1)} onCommit={(columns, session) => onChange({ columns }, session ?? `${el.id}:columns`)} min={1} max={40} ariaLabel="Answers per row" />
					</Row>
				</Section>
			</>
		);
	}

	if (type === "id" || type === "alpha" || type === "date") {
		return (
			<Section>
				<Heading el={el} onChange={onChange} />
				{type === "id" && <Count el={el} schema={schema} field="digits" label="Digits" max={40} onChange={onChange} />}
				{type === "alpha" && <Count el={el} schema={schema} field="letters" label="Letters" max={60} onChange={onChange} />}
				{type === "date" && (
					<div className="grid-2">
						<Row label="Format">
							<SelectInput value={str(el, schema, "format", "DDMMYYYY")} onChange={(format) => onChange({ format })} options={(DATE_FORMATS.includes(str(el, schema, "format")) ? DATE_FORMATS : [str(el, schema, "format"), ...DATE_FORMATS]).map((value) => ({ value, label: value }))} ariaLabel="Date format" />
						</Row>
						<Row label="Separator">
							<SelectInput
								value={str(el, schema, "separator", "/")}
								onChange={(separator) => onChange({ separator })}
								options={[
									{ value: "/", label: "/  slash" },
									{ value: "-", label: "-  dash" },
									{ value: "", label: "None" },
								]}
								ariaLabel="Separator"
							/>
						</Row>
					</div>
				)}
				<div className="dz-toggles">
					<Toggle el={el} schema={schema} field="writeIn" label="Write-in boxes above the bubbles" onChange={onChange} />
					<Toggle el={el} schema={schema} field="frame" label="Frame and heading band" onChange={onChange} />
				</div>
			</Section>
		);
	}

	if (type === "choice") {
		return (
			<Section>
				<Heading el={el} onChange={onChange} />
				<Row label="Options">
					<ChipsField values={list(el, schema, "options")} onChange={(options) => onChange({ options })} ariaLabel="Options" presets={CHOICE_PRESETS} maxLength={24} />
				</Row>
				<Row label="Direction">
					<Segmented
						size="sm"
						value={str(el, schema, "orientation", "horizontal") as "horizontal" | "vertical"}
						onChange={(orientation) => onChange({ orientation })}
						options={[
							{ value: "horizontal", label: "Across", icon: <Columns size={13} /> },
							{ value: "vertical", label: "Down", icon: <Rows size={13} /> },
						]}
					/>
				</Row>
				<Row label="Option text">
					<SelectInput
						value={str(el, schema, "labels", "auto")}
						onChange={(labels) => onChange({ labels })}
						options={[
							{ value: "auto", label: "Automatic" },
							{ value: "inside", label: "Inside the bubble" },
							{ value: "beside", label: "Beside the bubble" },
							{ value: "none", label: "None" },
						]}
						ariaLabel="Option text"
					/>
				</Row>
				<Toggle el={el} schema={schema} field="frame" label="Frame and heading band" onChange={onChange} />
			</Section>
		);
	}

	if (type === "barcode" || type === "qr") {
		return (
			<>
				<Section>
					<Heading el={el} onChange={onChange} />
				</Section>
				<Section title="What it encodes">
					<SourceEditor source={sourceOf(el, schema)} onChange={(source, session) => onChange({ source }, session ?? `${el.id}:source`)} knownColumns={knownColumns} id={el.id} />
				</Section>
				<Section title="Symbol">
					{type === "barcode" ? (
						<>
							<Row label="Type">
								<SelectInput
									value={str(el, schema, "symbology", "code128")}
									onChange={(symbology) => onChange({ symbology })}
									options={[
										{ value: "code128", label: "Code 128 (letters and digits)" },
										{ value: "code39", label: "Code 39 (capitals and digits)" },
										{ value: "ean13", label: "EAN-13 (12 or 13 digits)" },
									]}
									ariaLabel="Barcode type"
								/>
							</Row>
							<Toggle el={el} schema={schema} field="humanReadable" label="Print the value under the bars" onChange={onChange} />
						</>
					) : (
						<Row label="Error correction" help="Higher levels survive damage but need a larger code.">
							<Segmented
								size="sm"
								value={str(el, schema, "level", "M") as "L" | "M" | "Q" | "H"}
								onChange={(level) => onChange({ level })}
								options={[
									{ value: "L", label: "L" },
									{ value: "M", label: "M" },
									{ value: "Q", label: "Q" },
									{ value: "H", label: "H" },
								]}
							/>
						</Row>
					)}
				</Section>
			</>
		);
	}

	if (type === "icr") {
		return (
			<Section>
				<Heading el={el} onChange={onChange} />
				<div className="grid-2">
					<Count el={el} schema={schema} field="boxes" label="Boxes" max={80} onChange={onChange} />
					<Row label="Characters">
						<SelectInput
							value={str(el, schema, "charset", "digits")}
							onChange={(charset) => onChange({ charset })}
							options={[
								{ value: "digits", label: "Digits 0–9" },
								{ value: "letters", label: "Capital letters" },
								{ value: "alnum", label: "Letters and digits" },
							]}
							ariaLabel="Characters"
						/>
					</Row>
				</div>
				<p className="dz-note">Each box holds one handwritten character, read offline on this computer.</p>
			</Section>
		);
	}

	if (type === "handwriting") {
		return (
			<Section>
				<Heading el={el} onChange={onChange} />
				<Count el={el} schema={schema} field="lines" label="Guide lines" min={0} max={40} onChange={onChange} />
			</Section>
		);
	}

	if (type === "signature" || type === "photo") {
		return (
			<Section>
				<Heading el={el} onChange={onChange} />
				<Row label="Caption">
					<TextInput value={str(el, schema, "caption")} onCommit={(caption, session) => onChange({ caption }, session)} placeholder="None" ariaLabel="Caption" inputRef={textRef} />
				</Row>
			</Section>
		);
	}

	if (type === "text") return <TextContent el={el} schema={schema} onChange={onChange} knownColumns={knownColumns} textRef={textRef} />;

	if (type === "instructions") {
		return (
			<>
				<Section>
					<Heading el={el} onChange={onChange} />
					<Row label="Rules" help="One rule per line. Start a line with “- ” to force a bullet.">
						<TextArea value={str(el, schema, "text")} rows={6} onCommit={(text, session) => onChange({ text }, session)} ariaLabel="Instructions text" areaRef={textRef} />
					</Row>
				</Section>
				<Section title="Style">
					<Mm el={el} schema={schema} field="fontSize" label="Size" ariaLabel="Font size" unit="pt" min={2} max={60} step={0.5} onChange={onChange} />
					<div className="dz-toggles">
						<Toggle el={el} schema={schema} field="bullets" label="Bullets" onChange={onChange} />
						<Toggle el={el} schema={schema} field="markingGuide" label="Correct / wrong marking guide" onChange={onChange} />
					</div>
					<div className="grid-2">
						<Row label="Text colour">
							<ColorField value={(prop(el, schema, "color") as string | null) ?? null} onChange={(color, session) => onChange({ color }, session)} allowAuto ariaLabel="Text colour" autoLabel="Ink" />
						</Row>
						<Row label="Background">
							<ColorField value={(prop(el, schema, "fill") as string | null) ?? null} onChange={(fill, session) => onChange({ fill }, session)} allowAuto ariaLabel="Background" autoLabel="None" />
						</Row>
					</div>
				</Section>
			</>
		);
	}

	if (type === "image") return <ImageContent el={el} schema={schema} onChange={onChange} />;

	if (type === "line") {
		return (
			<Section>
				<div className="grid-2">
					<Mm el={el} schema={schema} field="width" label="Weight" step={0.1} min={0.05} max={10} onChange={onChange} />
				</div>
				<Row label="Colour">
					<ColorField value={(prop(el, schema, "color") as string | null) ?? null} onChange={(color, session) => onChange({ color }, session)} allowAuto ariaLabel="Line colour" autoLabel="Light ink" />
				</Row>
				<Toggle el={el} schema={schema} field="dash" label="Dashed" onChange={onChange} />
			</Section>
		);
	}

	if (type === "box") {
		return (
			<Section>
				<div className="grid-2">
					<Mm el={el} schema={schema} field="radius" label="Radius" min={0} max={100} onChange={onChange} />
					<Mm el={el} schema={schema} field="strokeWidth" label="Border" step={0.1} min={0} max={10} onChange={onChange} />
				</div>
				<div className="grid-2">
					<Row label="Fill">
						<ColorField value={(prop(el, schema, "fill") as string | null) ?? null} onChange={(fill, session) => onChange({ fill }, session)} allowAuto ariaLabel="Fill" autoLabel="None" />
					</Row>
					<Row label="Border colour">
						<ColorField value={(prop(el, schema, "color") as string | null) ?? null} onChange={(color, session) => onChange({ color }, session)} allowAuto ariaLabel="Border colour" autoLabel="Light ink" />
					</Row>
				</div>
				<Toggle el={el} schema={schema} field="dash" label="Dashed border" onChange={onChange} />
				<p className="dz-note">Boxes are decorative. They may sit behind other elements; use “Send to back” (Ctrl+[).</p>
			</Section>
		);
	}
	return null;
}

const BUILTIN_TOKENS = ["page", "pages", "copy", "serial"];

function TextContent({ el, schema, onChange, knownColumns, textRef }: { el: DesignElement; schema: DesignSchema; onChange: Change; knownColumns: string[]; textRef: React.RefObject<HTMLInputElement & HTMLTextAreaElement> }) {
	const align = str(el, schema, "align", "left") as "left" | "center" | "right";
	const valign = str(el, schema, "valign", "middle") as "top" | "middle" | "bottom";
	const insert = (token: string) => {
		const node = textRef.current;
		// Typed into the box at the caret, so it joins the typing around it as one undo step.
		if (node) insertAtCaret(node, `{${token}}`);
		else onChange({ text: `${str(el, schema, "text")}{${token}}` });
	};
	return (
		<>
			<Section>
				<Row label="Text">
					<TextArea value={str(el, schema, "text")} rows={3} onCommit={(text, session) => onChange({ text }, session)} ariaLabel="Text" areaRef={textRef} />
				</Row>
				<div className="dz-tokens">
					<span className="xsmall muted">Insert</span>
					{[...BUILTIN_TOKENS, ...knownColumns.slice(0, 6)].map((token) => (
						<button key={token} type="button" className="dz-token mono" onMouseDown={(event) => event.preventDefault()} onClick={() => insert(token)} data-tip={BUILTIN_TOKENS.includes(token) ? `Printed per page: ${token}` : `Value of the ${token} column`}>
							{`{${token}}`}
						</button>
					))}
				</div>
				<p className="dz-note">Placeholders are filled per page when printing: a data-list column, or page, pages, copy and serial.</p>
			</Section>
			<Section title="Style">
				<div className="grid-2">
					<Mm el={el} schema={schema} field="fontSize" label="Size" ariaLabel="Font size" unit="pt" min={2} max={120} step={0.5} onChange={onChange} />
					<div className="dz-style-toggles">
						<IconButton label="Bold" size="sm" active={bool(el, schema, "bold")} onClick={() => onChange({ bold: !bool(el, schema, "bold") })} aria-pressed={bool(el, schema, "bold")}>
							<TextB size={15} weight="bold" />
						</IconButton>
						<IconButton label="Italic" size="sm" active={bool(el, schema, "italic")} onClick={() => onChange({ italic: !bool(el, schema, "italic") })} aria-pressed={bool(el, schema, "italic")}>
							<TextItalic size={15} />
						</IconButton>
					</div>
				</div>
				<div className="row between wrap" style={{ gap: 8 }}>
					<Segmented
						size="sm"
						ariaLabel="Horizontal alignment"
						value={align}
						onChange={(value) => onChange({ align: value })}
						options={[
							{ value: "left", label: <><TextAlignLeft size={14} /><span className="sr-only">Left</span></> },
							{ value: "center", label: <><TextAlignCenter size={14} /><span className="sr-only">Centre</span></> },
							{ value: "right", label: <><TextAlignRight size={14} /><span className="sr-only">Right</span></> },
						]}
					/>
					<Segmented
						size="sm"
						ariaLabel="Vertical alignment"
						value={valign}
						onChange={(value) => onChange({ valign: value })}
						options={[
							{ value: "top", label: "Top" },
							{ value: "middle", label: "Middle" },
							{ value: "bottom", label: "Bottom" },
						]}
					/>
				</div>
				<Row label="Colour">
					<ColorField value={(prop(el, schema, "color") as string | null) ?? null} onChange={(color, session) => onChange({ color }, session)} allowAuto ariaLabel="Text colour" autoLabel="Ink" />
				</Row>
			</Section>
		</>
	);
}

function ImageContent({ el, schema, onChange }: { el: DesignElement; schema: DesignSchema; onChange: Change }) {
	const { toast } = useApp();
	const [busy, setBusy] = useState(false);
	const fileRef = useRef<HTMLInputElement>(null);
	const asset = str(el, schema, "asset");
	const status = useAsset(asset);
	const missing = status !== "ok";
	const locked = isLocked(el);
	const upload = async (file: File | undefined) => {
		if (!file) return;
		setBusy(true);
		try {
			const response = await uploadDesignAsset(file);
			refreshAsset(response.asset);
			const w = num(el, schema, "w", 30);
			const h = response.width > 0 ? Math.max(2, Math.round(((w * response.height) / response.width) * 2) / 2) : num(el, schema, "h", 15);
			// A locked image keeps its size: only the picture changes.
			onChange(locked ? { asset: response.asset } : { asset: response.asset, h });
			toast("success", "Image added", file.name);
		} catch (error) {
			toast("error", "Image not added", errorMessage(error));
		} finally {
			setBusy(false);
			if (fileRef.current) fileRef.current.value = "";
		}
	};
	const matchProportions = () => {
		const image = new Image();
		image.onload = () => {
			const w = num(el, schema, "w", 30);
			if (image.naturalWidth > 0) onChange({ h: Math.max(2, Math.round(((w * image.naturalHeight) / image.naturalWidth) * 2) / 2) });
		};
		image.src = designAssetUrl(asset);
	};
	return (
		<Section>
			<div
				className="dz-image-drop"
				onDragOver={(event) => event.preventDefault()}
				onDrop={(event) => {
					event.preventDefault();
					void upload(event.dataTransfer.files?.[0]);
				}}
			>
				{status === "ok" ? <img src={designAssetUrl(asset)} alt="" /> : status === "loading" ? <Spinner size={16} /> : <span className="xsmall muted">No image yet</span>}
			</div>
			<input ref={fileRef} type="file" hidden accept=".png,.jpg,.jpeg,.webp" onChange={(event) => void upload(event.target.files?.[0])} />
			<div className="row wrap">
				<Button size="sm" icon={busy ? <Spinner size={13} /> : <UploadSimple size={14} />} onClick={() => fileRef.current?.click()} disabled={busy}>
					{asset && !missing ? "Replace image" : "Upload image"}
				</Button>
				{asset && !missing && (
					<Button size="sm" variant="ghost" onClick={matchProportions} disabled={locked} data-tip={locked ? "Unlock to resize" : "Match proportions"} data-tip-desc={locked ? undefined : "Sets the height from the width so the picture is not stretched."}>
						Match proportions
					</Button>
				)}
			</div>
			<p className="dz-note">PNG, JPG or WEBP up to 12 MB. A transparent PNG prints best. Without an image, a dashed “LOGO” box marks the place while editing; nothing prints there (the exact preview and PDFs leave it empty).</p>
		</Section>
	);
}

// --------------------------------------------------------------- source

export function SourceEditor({ source, onChange, knownColumns, id }: { source: CodeSource; onChange: (source: CodeSource, session?: string) => void; knownColumns: string[]; id: string }) {
	const listId = `${id}-columns`;
	return (
		<div className="col gap-3">
			<Segmented
				size="sm"
				ariaLabel="Data source"
				value={source.type}
				onChange={(type) => {
					if (type === source.type) return;
					if (type === "column") onChange({ type: "column", column: knownColumns[0] ?? "Roll" });
					else if (type === "serial") onChange({ type: "serial", prefix: "", start: 1, digits: 6, step: 1 });
					else onChange({ type: "static", value: "" });
				}}
				options={[
					{ value: "column", label: "Data column" },
					{ value: "serial", label: "Serial number" },
					{ value: "static", label: "Fixed text" },
				]}
			/>
			{source.type === "column" && (
				<Row label="Column in the print list" help="Each printed sheet encodes this column's value from the CSV/XLSX list.">
					<TextInput value={source.column} onCommit={(column, session) => onChange({ type: "column", column: column.trim() }, session)} placeholder="Roll" ariaLabel="Column" list={listId} />
					<ColumnSuggestions id={listId} columns={knownColumns} />
				</Row>
			)}
			{source.type === "serial" && (
				<>
					<div className="grid-2">
						<Row label="Prefix">
							<TextInput value={source.prefix} onCommit={(prefix, session) => onChange({ ...source, prefix }, session)} placeholder="None" ariaLabel="Serial prefix" maxLength={24} />
						</Row>
						<Row label="Start">
							<StepperField value={source.start} onCommit={(start, session) => onChange({ ...source, start }, session)} min={0} max={999999999} ariaLabel="Serial start" />
						</Row>
						<Row label="Digits">
							<StepperField value={source.digits} onCommit={(digits, session) => onChange({ ...source, digits }, session)} min={1} max={30} ariaLabel="Serial digits" />
						</Row>
						<Row label="Step">
							<StepperField value={source.step} onCommit={(step, session) => onChange({ ...source, step }, session)} min={1} max={1000} ariaLabel="Serial step" />
						</Row>
					</div>
					<p className="dz-example">
						<span className="muted">Sheets print</span> <span className="mono">{serialText(source, 0)}</span>, <span className="mono">{serialText(source, 1)}</span>, <span className="mono">{serialText(source, 2)}</span> …
					</p>
				</>
			)}
			{source.type === "static" && (
				<Row label="Text">
					<TextInput value={source.value} onCommit={(value, session) => onChange({ type: "static", value }, session)} placeholder="e.g. EXAM-2026" ariaLabel="Fixed text" />
				</Row>
			)}
		</div>
	);
}

// --------------------------------------------------------------- layout

function LayoutTab({ el, schema, onChange, layoutEl, keptInside = false }: { el: DesignElement; schema: DesignSchema; onChange: Change; layoutEl: LayoutElement | undefined; keptInside?: boolean }) {
	const type = el.type;
	const bounds = layoutEl?.bounds;
	const locked = isLocked(el);
	const lockedNote = <p className="dz-note">Locked: unlock (Ctrl+/) to move or resize it.</p>;
	const reads = Boolean(layoutEl && (layoutEl.bubbles.length || layoutEl.zones.length));
	const keptNote = (
		<p className="dz-note dz-kept-note" role="status">
			<ArrowsInCardinal size={13} /> Kept inside the corner markers{reads ? ": what the scanner reads stays inside the dashed frame." : "."}
		</p>
	);
	const position =
		type === "line" ? (
			<Section title="Ends">
				<div className="grid-2">
					<NumField label="X1" value={el.x} onCommit={(x, session) => onChange({ x }, session ?? `${el.id}:x`)} ariaLabel="Start X" disabled={locked} />
					<NumField label="Y1" value={el.y} onCommit={(y, session) => onChange({ y }, session ?? `${el.id}:y`)} ariaLabel="Start Y" disabled={locked} />
					<Mm el={el} schema={schema} field="x2" label="X2" onChange={onChange} fallback={el.x + 60} min={-1000} disabled={locked} />
					<Mm el={el} schema={schema} field="y2" label="Y2" onChange={onChange} fallback={el.y} min={-1000} disabled={locked} />
				</div>
				{locked ? (
					lockedNote
				) : keptInside ? (
					keptNote
				) : (
					<p className="dz-note">
						Length {(Math.hypot(num(el, schema, "x2", el.x + 60) - el.x, num(el, schema, "y2", el.y) - el.y)).toFixed(1)} mm · drag an end on the page, hold Shift to keep it straight.
					</p>
				)}
			</Section>
		) : (
			<Section title="Position" aside={bounds ? <span className="xsmall muted num">{`${bounds[2].toFixed(1)} × ${bounds[3].toFixed(1)} mm`}</span> : undefined}>
				<div className="grid-2">
					<NumField label="X" value={el.x} onCommit={(x, session) => onChange({ x }, session ?? `${el.id}:x`)} ariaLabel="X position" disabled={locked} />
					<NumField label="Y" value={el.y} onCommit={(y, session) => onChange({ y }, session ?? `${el.id}:y`)} ariaLabel="Y position" disabled={locked} />
					{["text", "box", "handwriting", "signature", "photo", "image", "instructions", "barcode"].includes(type) && (
						<>
							<Mm el={el} schema={schema} field="w" label="W" onChange={onChange} min={0.5} fallback={40} disabled={locked} />
							<Mm el={el} schema={schema} field="h" label="H" onChange={onChange} min={0.5} fallback={10} disabled={locked} />
						</>
					)}
					{type === "qr" && <Mm el={el} schema={schema} field="size" label="Size" onChange={onChange} min={5} max={200} fallback={20} disabled={locked} />}
				</div>
				{locked ? lockedNote : keptInside ? keptNote : <p className="dz-note">Arrow keys nudge 0.5 mm, Shift + arrow 5 mm. Hold Ctrl while dragging to place freely. Elements stay inside the corner markers.</p>}
			</Section>
		);

	return (
		<>
			{position}
			{BUBBLE_TYPES.includes(type) && (
				<Section title="Bubbles" aside={<span className="xsmall muted">spacing ≥ bubble + 1 mm</span>}>
					<div className="grid-2">
						<Mm el={el} schema={schema} field="bubble" label="⌀" ariaLabel="Bubble diameter" onChange={onChange} min={1} max={40} step={0.1} fallback={5} />
						<Mm el={el} schema={schema} field="pitch" label="↔" ariaLabel="Spacing across" onChange={onChange} min={1} max={40} step={0.1} fallback={7} />
						<Mm el={el} schema={schema} field="row" label="↕" ariaLabel="Spacing down" onChange={onChange} min={1} max={40} step={0.1} fallback={7} />
						{(MCQ_TYPES.includes(type) || type === "matrix" || type === "numeric") && <Mm el={el} schema={schema} field="blockGap" label="Gap" ariaLabel="Gap between blocks" onChange={onChange} min={0} max={200} fallback={6} />}
					</div>
					<p className="dz-note">
						⌀ bubble diameter · ↔ spacing across · ↕ spacing down{MCQ_TYPES.includes(type) || type === "matrix" || type === "numeric" ? " · Gap between blocks" : ""}. Keep spacing at least bubble + 1 mm; bubble + 1.5 mm is easier to fill.
					</p>
				</Section>
			)}
			{type === "icr" && (
				<Section title="Boxes">
					<div className="grid-2">
						<Mm el={el} schema={schema} field="box" label="Box" onChange={onChange} min={2} max={40} fallback={6} />
						<Mm el={el} schema={schema} field="gap" label="Gap" onChange={onChange} min={0} max={40} fallback={1} />
					</div>
				</Section>
			)}
			{(type === "barcode" || type === "qr") && (
				<Section title="Quiet zone" aside={<span className="xsmall muted">white margin scanners need</span>}>
					<div className="grid-2">
						<Mm el={el} schema={schema} field="quiet" label="Margin" onChange={onChange} min={0} max={50} fallback={3} />
					</div>
				</Section>
			)}
		</>
	);
}

// --------------------------------------------------------------- data

function DataTab({ el, schema, onChange, layoutEl, knownColumns, focus }: { el: DesignElement; schema: DesignSchema; onChange: Change; layoutEl: LayoutElement | undefined; knownColumns: string[]; focus: { id: string; nonce: number } | null }) {
	const { ai } = useApp();
	// AI chosen for a handwriting box without a key: it is set to AI all the same, and the key is asked for (owner, 1 November 2026).
	const [keyOpen, setKeyOpen] = useState(false);
	const nameRef = useFocusRequest(focus, el);
	const type = el.type;
	const columns = layoutEl?.columns ?? [];
	const columnsPreview = columns.length ? (columns.length > 3 ? `${columns[0]}, ${columns[1]} … ${columns[columns.length - 1]}` : columns.join(", ")) : "";
	const roleRow = (
		<Row label="Used as">
			<SelectInput value={str(el, schema, "role", "info")} onChange={(role) => onChange({ role })} options={ROLE_OPTIONS} ariaLabel="Used as" />
		</Row>
	);
	const required = (label: string) => <BubbleCheck square checked={bool(el, schema, "required")} onChange={(value) => onChange({ required: value })} label={label} />;
	const output = columnsPreview ? (
		<div className="dz-output">
			<span className="xsmall muted">Output {columns.length === 1 ? "column" : `columns (${columns.length})`}</span>
			<span className="mono small truncate" data-tip={columns.length > 3 ? columns.join(", ") : undefined}>
				{columnsPreview}
			</span>
		</div>
	) : null;

	if (MCQ_TYPES.includes(type) || type === "matrix") {
		return (
			<Section>
				<Row label="Column prefix" help="Questions are saved as prefix + number, e.g. Q1, Q2.">
					<TextInput value={str(el, schema, "prefix", "Q")} onCommit={(prefix, session) => onChange({ prefix: prefix.trim() }, session)} ariaLabel="Column prefix" mono maxLength={20} inputRef={nameRef} />
				</Row>
				{output}
				{roleRow}
				<div className="dz-toggles">
					{MCQ_TYPES.includes(type) && <Toggle el={el} schema={schema} field="multi" label="Several marks allowed" description="Off: two marks on one question are flagged for review." onChange={onChange} />}
					{required("Flag questions left blank")}
				</div>
			</Section>
		);
	}

	if (type === "numeric") {
		const single = num(el, schema, "questions", 1) === 1;
		return (
			<Section>
				{single ? (
					<Row label="Column name">
						<TextInput value={str(el, schema, "name")} onCommit={(name, session) => onChange({ name: name.trim() }, session)} ariaLabel="Column name" mono inputRef={nameRef} maxLength={64} />
					</Row>
				) : (
					<Row label="Column prefix" help="Each answer is saved as prefix + number.">
						<TextInput value={str(el, schema, "prefix", "Q")} onCommit={(prefix, session) => onChange({ prefix: prefix.trim() }, session)} ariaLabel="Column prefix" mono inputRef={nameRef} maxLength={20} />
					</Row>
				)}
				{output}
				{roleRow}
				{required("Flag answers left blank")}
			</Section>
		);
	}

	const nameRow = (help?: string) => (
		<Row label="Column name" help={help}>
			<TextInput value={str(el, schema, "name")} onCommit={(name, session) => onChange({ name: name.trim() }, session)} ariaLabel="Column name" mono inputRef={nameRef} maxLength={64} />
		</Row>
	);

	if (type === "id" || type === "alpha" || type === "date" || type === "choice") {
		const prefill = prop(el, schema, "prefill") as { column?: string; align?: string } | null;
		const listId = `${el.id}-prefill-columns`;
		return (
			<>
				<Section>
					{nameRow("The value read from this grid is saved under this name.")}
					{roleRow}
					{required("Flag sheets where it is left blank")}
				</Section>
				<Section title="Pre-print from the data list">
					<Switch
						checked={Boolean(prefill?.column)}
						onChange={(on) => onChange({ prefill: on ? { column: str(el, schema, "name") || "Roll", ...(type === "choice" ? {} : { align: "left" }) } : null })}
						label="Fill the bubbles for each candidate"
						description="Each printed sheet comes with this grid already marked from a CSV/XLSX column."
					/>
					{prefill?.column && (
						<div className="grid-2">
							<Row label="Column">
								{/* An emptied box keeps the last column (the switch above turns pre-printing off). */}
								<TextInput value={prefill.column} onCommit={(column, session) => column.trim() && onChange({ prefill: { ...prefill, column: column.trim() } }, session)} ariaLabel="Prefill column" list={listId} />
								<ColumnSuggestions id={listId} columns={knownColumns} />
							</Row>
							{type !== "choice" && (
								<Row label="Short values">
									<SelectInput
										value={prefill.align ?? "left"}
										onChange={(align) => onChange({ prefill: { ...prefill, align } })}
										options={[
											{ value: "left", label: "Align left" },
											{ value: "right", label: "Align right" },
											...(type === "id" ? [{ value: "pad", label: "Pad with zeros" }] : []),
										]}
										ariaLabel="Short values"
									/>
								</Row>
							)}
						</div>
					)}
				</Section>
			</>
		);
	}

	if (type === "barcode" || type === "qr") {
		return (
			<Section>
				{nameRow("The decoded value is saved under this name when sheets are scanned.")}
				{required("Flag sheets where the code cannot be read")}
			</Section>
		);
	}

	if (type === "icr") {
		return (
			<Section>
				{nameRow()}
				{required("Flag sheets where the boxes are empty")}
			</Section>
		);
	}

	if (type === "handwriting") {
		const engine = str(el, schema, "engine", "gemini") as "gemini" | "local";
		return (
			<Section>
				{nameRow()}
				<Row
					label="Read with"
					help={
						engine === "gemini"
							? ai.configured
								? "Read with AI when sheets are processed. With Without AI on the Process screen, it is read on this computer."
								: (
									<>
										Set to AI, but this computer has no AI key yet: until one is added, processing reads this box offline.{" "}
										<button type="button" className="link-button" onClick={() => setKeyOpen(true)}>
											Add AI key
										</button>
									</>
								)
							: "Read on this computer when sheets are processed. With AI check on the Process screen sends only its unclear values to AI."
					}
				>
					<Segmented
						size="sm"
						value={engine}
						onChange={(next) => {
							onChange(next === "local" && str(el, schema, "charset", "text") === "text" ? { engine: next, ...kindPatch(guessTextKind(str(el, schema, "name"))) } : { engine: next });
							if (next === "gemini" && !ai.configured) setKeyOpen(true);
						}}
						options={[
							{ value: "local", label: "Offline (on this computer)", tip: "Offline (on this computer)", tipDesc: "Free, read on this computer. With AI check on the Process screen, only its unclear values go to AI. Kind of text limits what the reader may return." },
							{
								value: "gemini",
								label: "AI (most accurate)",
								tip: "AI (most accurate)",
								tipDesc: ai.configured
									? "Best on messy writing. Read with AI when sheets are processed, unless Without AI is chosen on the Process screen."
									: "Best on messy writing. This computer has no AI key yet: choosing AI asks for one.",
							},
						]}
					/>
				</Row>
				<Row
					label="Kind of text"
					help={
						engine === "local"
							? "Limits what the offline reader may return, which removes most misreads. Read on this computer, alongside bubble reading."
							: "How the reader on this computer reads this box (before AI checks it, or with Without AI), and what the check below expects of every reading, AI's too."
					}
				>
					<SelectInput value={str(el, schema, "charset", "text")} onChange={(charset) => onChange(kindPatch(charset))} options={TEXT_KINDS} ariaLabel="Kind of text" />
				</Row>
				{CHECKED_KINDS[str(el, schema, "charset", "text")] && (
					<Row label="" help={CHECKED_KINDS[str(el, schema, "charset", "text")].help}>
						<BubbleCheck square checked={el.check === true} onChange={(on) => onChange({ check: on ? true : undefined })} label={CHECKED_KINDS[str(el, schema, "charset", "text")].label} />
					</Row>
				)}
				{engine !== "local" && (
					<Row label="Hint" help="Tells the reader what to expect, e.g. “the candidate's full name”.">
						<TextInput value={str(el, schema, "hint")} onCommit={(hint, session) => onChange({ hint }, session)} placeholder="None" ariaLabel="Hint" maxLength={200} />
					</Row>
				)}
				<AiKeyDialog open={keyOpen} onClose={() => setKeyOpen(false)} title="Add an AI key to read this box with AI" description="The box is set to AI in this design (save it as usual).">
					<p className="small secondary-text">Without a key, processing reads this box offline, on this computer. Nothing is lost by adding the key later, in Settings or here.</p>
				</AiKeyDialog>
			</Section>
		);
	}

	if (type === "signature" || type === "photo") {
		const capture = bool(el, schema, "capture");
		return (
			<Section>
				<Switch checked={capture} onChange={(value) => onChange({ capture: value })} label="Save a cut-out image of this box" description="Each processed sheet keeps a picture of the box, linked from the results." />
				{capture && nameRow()}
			</Section>
		);
	}
	return null;
}

// =============================================================== multiple

/** Several elements selected: arrange them, lock them, duplicate or delete them together. */
export function MultiInspector({
	count,
	summary,
	movable,
	resizable,
	allLocked,
	onAlign,
	onDistribute,
	onMatch,
	onToggleLock,
	onDuplicate,
	onDelete,
}: {
	count: number;
	summary: string;
	/** Unlocked elements in the selection (only these move). */
	movable: number;
	/** Unlocked elements whose size can be set (boxes, text, codes…), the first selected excluded. */
	resizable: number;
	allLocked: boolean;
	onAlign: (edge: AlignEdge) => void;
	onDistribute: (axis: "x" | "y") => void;
	onMatch: (dimension: "width" | "height") => void;
	onToggleLock: () => void;
	onDuplicate: () => void;
	onDelete: () => void;
}) {
	const locked = count - movable;
	return (
		<div className="dz-inspector-body">
			<div className="dz-el-head">
				<span className="dz-el-icon" aria-hidden>
					<span className="num small">{count}</span>
				</span>
				<div className="col grow" style={{ gap: 0, minWidth: 0 }}>
					<h3>{count} elements selected</h3>
					<span className="xsmall muted truncate" data-tip={summary.length > 36 ? summary : undefined}>
						{summary}
					</span>
				</div>
			</div>
			{locked > 0 && (
				<p className="dz-multi-locked">
					<Lock size={13} weight="fill" /> {locked} locked {locked === 1 ? "element stays" : "elements stay"} in place.
				</p>
			)}
			<Section title="Align">
				<div className="dz-align-grid">
					{ALIGN_COMMANDS.map((command) => (
						<IconButton key={command.edge} label={command.label} data-tip-key={command.keys} onClick={() => onAlign(command.edge)} disabled={movable < 2}>
							{command.icon}
						</IconButton>
					))}
				</div>
			</Section>
			<Section title="Spacing and size">
				<div className="dz-align-grid four">
					<IconButton label="Distribute horizontally" data-tip-key="Alt+Shift+H" data-tip-desc="Equal gaps between the elements, left to right (three or more)." onClick={() => onDistribute("x")} disabled={movable < 3}>
						<ArrowsHorizontal size={17} />
					</IconButton>
					<IconButton label="Distribute vertically" data-tip-key="Alt+Shift+V" data-tip-desc="Equal gaps between the elements, top to bottom (three or more)." onClick={() => onDistribute("y")} disabled={movable < 3}>
						<ArrowsVertical size={17} />
					</IconButton>
					<IconButton label="Match widths" data-tip-desc="Gives every resizable element the width of the first one selected (bubble blocks are sized by their rows and spacing)." onClick={() => onMatch("width")} disabled={resizable < 1}>
						<ArrowsOutLineHorizontal size={17} />
					</IconButton>
					<IconButton label="Match heights" data-tip-desc="Gives every resizable element the height of the first one selected (bubble blocks are sized by their rows and spacing)." onClick={() => onMatch("height")} disabled={resizable < 1}>
						<ArrowsOutLineVertical size={17} />
					</IconButton>
				</div>
			</Section>
			<div className="dz-actions">
				<Button size="sm" icon={allLocked ? <LockSimpleOpen size={14} /> : <Lock size={14} />} onClick={onToggleLock} data-tip={allLocked ? "Unlock all" : "Lock all in place"} data-tip-key="Ctrl+/">
					{allLocked ? "Unlock all" : "Lock all"}
				</Button>
				<span className="dz-actions-icons">
					<IconButton label="Duplicate" size="sm" data-tip-key="Ctrl+D" onClick={onDuplicate}>
						<Copy size={15} />
					</IconButton>
				</span>
				<Button size="sm" variant="danger" className="dz-actions-end" icon={<Trash size={14} />} onClick={onDelete} disabled={movable === 0} data-tip={movable === 0 ? "Unlock to delete" : "Delete"} data-tip-key="Del">
					Delete {locked ? `${movable} unlocked` : count}
				</Button>
			</div>
		</div>
	);
}

// =============================================================== page

export function PageSettings({
	design,
	schema,
	description,
	onDescription,
	onChange,
	onDefaults,
}: {
	design: Design;
	schema: DesignSchema;
	description: string;
	onDescription: (value: string) => void;
	onChange: (patch: Partial<Design>, coalesce?: string) => void;
	onDefaults: (part: "page" | "markers" | "theme") => void;
}) {
	const page = design.page;
	const sizes = Object.entries(schema.pageSizes);
	const custom = page.size === "custom";
	const count = design.elements.length;
	const markerMin = (schema as DesignSchema & { markerMinSize?: number }).markerMinSize ?? MARKER_MIN;
	return (
		<div className="dz-inspector-body">
			<div className="dz-el-head">
				<span className="dz-el-icon" aria-hidden>
					<File size={18} />
				</span>
				<div className="col grow" style={{ gap: 0, minWidth: 0 }}>
					<h3>Page</h3>
					<span className="xsmall muted truncate">
						{count ? `${count} element${count === 1 ? "" : "s"} · click one to edit it` : "Add elements from the rail on the left"}
					</span>
				</div>
			</div>
			<Section title="Paper" aside={<DefaultsButton isDefault={pageIsDefault(page, schema)} onClick={() => onDefaults("page")} what={`the paper (${schema.page.size}, ${schema.page.orientation}, ${schema.page.margin} mm margin)`} />}>
				<div className="grid-2">
					<Row label="Size">
						<SelectInput
							value={page.size}
							onChange={(size) => {
								if (size === "custom") {
									const current = schema.pageSizes[page.size] ?? [Number(page.width) || 210, Number(page.height) || 297];
									onChange({ page: { ...page, size, width: current[0], height: current[1] } });
								} else onChange({ page: { ...page, size } });
							}}
							options={[...sizes.map(([name, [w, h]]) => ({ value: name, label: `${name} · ${w} × ${h}` })), { value: "custom", label: "Custom size" }]}
							ariaLabel="Paper size"
						/>
					</Row>
					<Row label="Orientation">
						<Segmented
							size="sm"
							value={page.orientation}
							onChange={(orientation) => onChange({ page: { ...page, orientation } })}
							options={[
								{ value: "portrait", label: "Portrait" },
								{ value: "landscape", label: "Landscape" },
							]}
						/>
					</Row>
				</div>
				{custom && (
					<div className="grid-2">
						<NumField label="W" value={Number(page.width) || 210} onCommit={(width, session) => onChange({ page: { ...page, width } }, session ?? "page:w")} min={50} max={1200} ariaLabel="Paper width" limitNote={PAPER_LIMITS} />
						<NumField label="H" value={Number(page.height) || 297} onCommit={(height, session) => onChange({ page: { ...page, height } }, session ?? "page:h")} min={50} max={1200} ariaLabel="Paper height" limitNote={PAPER_LIMITS} />
					</div>
				)}
				<div className="grid-2">
					<NumField label="Margin" value={Number(page.margin)} onCommit={(margin, session) => onChange({ page: { ...page, margin } }, session ?? "page:margin")} min={0} max={50} ariaLabel="Printable margin" limitNote={{ max: "At most 50 mm" }} />
				</div>
				<p className="dz-note">Most printers cannot print the outer 4–6 mm. Elements outside the margin get a warning.</p>
			</Section>
			<Section title="Corner markers" aside={<DefaultsButton isDefault={markersAreDefault(design.markers, schema)} onClick={() => onDefaults("markers")} what={`the corner markers (${schema.markers.size} mm, ${schema.markers.inset} mm from the edge)`} />}>
				<div className="grid-2">
					<NumField
						label="Size"
						value={Number(design.markers.size)}
						onCommit={(size, session) => onChange({ markers: { ...design.markers, size } }, session ?? "markers:size")}
						min={markerMin}
						max={30}
						ariaLabel="Marker size"
						tip="Marker size"
						tipDesc={`${markerMin} mm or more: smaller markers are hard to find on scans.`}
						limitNote={{ min: `At least ${markerMin} mm: smaller markers are hard to find on scans`, max: "At most 30 mm" }}
					/>
					<NumField label="Inset" value={Number(design.markers.inset)} onCommit={(inset, session) => onChange({ markers: { ...design.markers, inset } }, session ?? "markers:inset")} min={0} max={60} ariaLabel="Marker inset" limitNote={{ max: "At most 60 mm" }} />
				</div>
				<p className="dz-note">The four targets let CRATOR straighten every scan. Elements stay inside them; bubbles, codes and read boxes stay inside the dashed frame between them.</p>
			</Section>
			<Section title="Look" aside={<DefaultsButton isDefault={themeIsDefault(design.theme, schema)} onClick={() => onDefaults("theme")} what="the ink, accent, font and bubble letters" />}>
				<div className="grid-2">
					<Row label="Ink">
						<ColorField value={design.theme.ink} onChange={(ink, session) => ink && onChange({ theme: { ...design.theme, ink } }, session)} ariaLabel="Ink colour" />
					</Row>
					<Row label="Accent">
						<ColorField value={design.theme.accent} onChange={(accent, session) => accent && onChange({ theme: { ...design.theme, accent } }, session)} ariaLabel="Accent colour" />
					</Row>
				</div>
				<Row label="Font">
					<SelectInput value={design.theme.font} onChange={(font) => onChange({ theme: { ...design.theme, font } })} options={FONTS} ariaLabel="Font" />
				</Row>
				<Row label="Letters inside bubbles">
					<Segmented
						size="sm"
						value={design.theme.bubbleLabels}
						onChange={(bubbleLabels) => onChange({ theme: { ...design.theme, bubbleLabels } })}
						options={[
							{ value: "inside", label: "Show" },
							{ value: "none", label: "Hide" },
						]}
					/>
				</Row>
				<p className="dz-note">Bubble letters print in a light accent tint so scanners ignore them.</p>
			</Section>
			<Section title="Description">
				<TextArea value={description} onCommit={(value) => onDescription(value)} rows={3} ariaLabel="Description" placeholder="What this sheet is for (shown in the template library)" />
			</Section>
		</div>
	);
}

// =============================================================== lists

/** Layers, top of the stack first (as printed: later elements draw over earlier ones). */
export function LayersList({
	design,
	schema,
	selection,
	issues,
	hidden,
	onSelect,
	onHover,
	onToggleLock,
	onToggleHidden,
	onReveal,
}: {
	design: Design;
	schema: DesignSchema;
	selection: string[];
	issues: Map<string, { errors: LintItem[]; warnings: LintItem[] }>;
	hidden: Set<string>;
	onSelect: (id: string, event: React.MouseEvent) => void;
	onHover: (id: string | null) => void;
	onToggleLock: (id: string) => void;
	onToggleHidden: (id: string) => void;
	onReveal: (id: string) => void;
}) {
	const items = [...design.elements].reverse();
	if (!items.length) return <p className="ws-layers-empty">Nothing on the sheet yet. Add elements from the rail on the left, or drag them onto the page.</p>;
	return (
		<div className="ws-layers" role="list" aria-label="Layers">
			{items.map((el) => {
				const entry = issues.get(el.id);
				const name = elementName(el, schema);
				const label = typeLabel(el.type);
				return (
					<LayerRow
						key={el.id}
						layerKey={el.id}
						icon={<TypeIcon type={el.type} size={15} />}
						name={name}
						detail={name !== label ? label : undefined}
						selected={selection.includes(el.id)}
						locked={isLocked(el)}
						hidden={hidden.has(el.id)}
						warn={entry?.errors.length ? "error" : entry?.warnings.length ? "warning" : null}
						onSelect={(event) => onSelect(el.id, event)}
						onToggleLock={() => onToggleLock(el.id)}
						onToggleHidden={() => onToggleHidden(el.id)}
						onHover={(inside) => onHover(inside ? el.id : null)}
						onReveal={() => onReveal(el.id)}
					/>
				);
			})}
		</div>
	);
}

/** Lint messages about where an element sits relative to the page and the corner markers (fixed by "Move inside the markers"). */
const POSITION_ISSUE = /corner marker|between the four markers|beyond the page edge/i;

export function IssuesList({
	lint,
	design,
	schema,
	onSelect,
	outside,
	onMoveInside,
}: {
	lint: LintItem[];
	design: Design;
	schema: DesignSchema;
	onSelect: (id: string) => void;
	/** Elements outside the area their kind may use (or on a marker's clear square). */
	outside?: Set<string>;
	onMoveInside?: (ids: string[]) => void;
}) {
	if (!lint.length) {
		return (
			<div className="dz-all-clear">
				<CheckCircle size={28} weight="duotone" />
				<strong>No issues</strong>
				<span className="small muted">The layout is clear of problems. Save it, then print or scan.</span>
			</div>
		);
	}
	const names = new Map(design.elements.map((el) => [el.id, el]));
	const groups: Array<["error" | "warning", LintItem[]]> = [
		["error", lint.filter((item) => item.level === "error")],
		["warning", lint.filter((item) => item.level === "warning")],
	];
	const movable = outside && onMoveInside ? Array.from(outside).filter((id) => names.has(id) && !isLocked(names.get(id))) : [];
	return (
		<div className="dz-issues">
			{onMoveInside && movable.length > 1 && (
				<div className="dz-issues-fixall">
					<span>{movable.length} elements are outside the corner markers</span>
					<MoveInsideButton locked={false} onClick={() => onMoveInside(movable)} label="Move all inside" tipDesc="Moves each of them the shortest way back inside the corner markers. Locked elements stay." />
				</div>
			)}
			{groups.map(([level, items]) =>
				items.length ? (
					<div key={level} className="col" style={{ gap: 6 }}>
						<h4 className={`dz-issues-head ${level}`}>
							{level === "error" ? <WarningCircle size={14} weight="fill" /> : <Warning size={14} weight="fill" />}
							{items.length} {level === "error" ? (items.length === 1 ? "error to fix before saving" : "errors to fix before saving") : items.length === 1 ? "warning" : "warnings"}
						</h4>
						<ul className="dz-issue-list">
							{items.map((item, index) => {
								const el = item.element ? names.get(item.element) : undefined;
								const content = (
									<>
										<span className="dz-issue-msg">{item.message}</span>
										{el && (
											<span className="dz-issue-el">
												<TypeIcon type={el.type} size={12} />
												{elementName(el, schema)}
											</span>
										)}
									</>
								);
								const fixable = Boolean(el && onMoveInside && outside?.has(el.id) && POSITION_ISSUE.test(item.message));
								return (
									<li key={index} className={fixable ? "has-fix" : undefined}>
										{el ? (
											<button type="button" className={`dz-issue-item ${level}`} onClick={() => onSelect(el.id)}>
												{content}
											</button>
										) : (
											<div className={`dz-issue-item ${level} static`}>{content}</div>
										)}
										{fixable && el && <MoveInsideButton locked={isLocked(el)} onClick={() => onMoveInside?.([el.id])} />}
									</li>
								);
							})}
						</ul>
					</div>
				) : null,
			)}
		</div>
	);
}
