import { ReactNode, useEffect, useRef, useState } from "react";
import {
	AlignBottom,
	AlignCenterHorizontal,
	AlignCenterVertical,
	AlignLeft,
	AlignRight,
	AlignTop,
	ArrowLineDown,
	ArrowLineUp,
	CheckCircle,
	Columns,
	Copy,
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
import { useApp } from "../lib/store";
import { BubbleCheck, Button, IconButton, NumberStepper, Segmented, Spinner, Switch } from "../ui";
import { elementName, TypeIcon, typeLabel } from "./catalog";
import { ChipsField, ColorField, NumField, Row, Section, SelectInput, Tabs, TextArea, TextInput } from "./controls";
import { bool, BUBBLE_TYPES, list, MCQ_TYPES, num, prop, serialText, sourceOf, str } from "./model";
import { refreshAsset, useAsset } from "./SheetArt";
import { guessTextKind, TEXT_KINDS } from "../lib/textKinds";

export type ElementTab = "content" | "layout" | "data";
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
	knownColumns,
	focus,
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
	knownColumns: string[];
	focus: { id: string; nonce: number } | null;
}) {
	const tabs = tabsFor(el.type);
	const active = tabs.includes(tab) ? tab : "content";
	const errors = issues.filter((item) => item.level === "error");
	const warnings = issues.filter((item) => item.level === "warning");
	return (
		<div className="dz-inspector-body">
			<div className="dz-el-head">
				<span className="dz-el-icon" aria-hidden>
					<TypeIcon type={el.type} size={18} />
				</span>
				<div className="col grow" style={{ gap: 0 }}>
					<h3 className="truncate" title={elementName(el, schema)}>
						{elementName(el, schema)}
					</h3>
					<span className="xsmall muted truncate">
						{typeLabel(el.type)} · <span className="mono">{el.id}</span>
					</span>
				</div>
				<div className="dz-el-actions">
					<IconButton label="Duplicate (Ctrl+D)" size="sm" onClick={onDuplicate}>
						<Copy size={15} />
					</IconButton>
					<IconButton label="Bring to front" size="sm" onClick={onFront}>
						<ArrowLineUp size={15} />
					</IconButton>
					<IconButton label="Send to back" size="sm" onClick={onBack}>
						<ArrowLineDown size={15} />
					</IconButton>
					<IconButton label="Delete (Del)" size="sm" onClick={onDelete} className="dz-danger-icon">
						<Trash size={15} />
					</IconButton>
				</div>
			</div>
			{(errors.length > 0 || warnings.length > 0) && (
				<ul className="dz-el-issues">
					{[...errors, ...warnings].slice(0, 4).map((item, index) => (
						<li key={index} className={item.level}>
							{item.level === "error" ? <WarningCircle size={14} weight="fill" /> : <Warning size={14} weight="fill" />}
							<span>{item.message}</span>
						</li>
					))}
					{errors.length + warnings.length > 4 && <li className="more">+{errors.length + warnings.length - 4} more in Issues</li>}
				</ul>
			)}
			<div className="dz-el-tabs">
				<Tabs variant="pill" ariaLabel="Element properties" value={active} onChange={onTab} tabs={tabs.map((value) => ({ value, label: TAB_LABEL[value] }))} />
			</div>
			<div className="dz-tab-panel" role="tabpanel" key={`${el.id}-${active}`}>
				{active === "content" && <ContentTab el={el} schema={schema} onChange={onChange} knownColumns={knownColumns} focus={focus} />}
				{active === "layout" && <LayoutTab el={el} schema={schema} onChange={onChange} layoutEl={layoutEl} />}
				{active === "data" && <DataTab el={el} schema={schema} onChange={onChange} layoutEl={layoutEl} knownColumns={knownColumns} focus={focus} />}
			</div>
		</div>
	);
}

// --------------------------------------------------------------- shared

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
			<TextInput value={el.title ?? ""} onCommit={(title) => onChange({ title })} placeholder="None" ariaLabel="Heading" maxLength={120} />
		</Row>
	);
}

function Toggle({ el, schema, field, label, description, onChange }: { el: DesignElement; schema: DesignSchema; field: string; label: string; description?: string; onChange: Change }) {
	return <Switch checked={bool(el, schema, field)} onChange={(value) => onChange({ [field]: value })} label={label} description={description} />;
}

function Count({ el, schema, field, label, min = 1, max = 2000, onChange, help }: { el: DesignElement; schema: DesignSchema; field: string; label: string; min?: number; max?: number; onChange: Change; help?: ReactNode }) {
	return (
		<Row label={label} help={help}>
			<NumberStepper value={num(el, schema, field, min)} onChange={(value) => onChange({ [field]: value }, `${el.id}:${field}`)} min={min} max={max} ariaLabel={label} />
		</Row>
	);
}

function Mm({ el, schema, field, label, onChange, min = 0, max = 2000, step = 0.5, unit = "mm", fallback = 0, decimals = 2 }: { el: DesignElement; schema: DesignSchema; field: string; label: string; onChange: Change; min?: number; max?: number; step?: number; unit?: string; fallback?: number; decimals?: number }) {
	return <NumField label={label} value={num(el, schema, field, fallback)} onCommit={(value) => onChange({ [field]: value }, `${el.id}:${field}`)} min={min} max={max} step={step} unit={unit} decimals={decimals} ariaLabel={label} />;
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
								onCommit={(value) => onChange({ rowsPerBlock: value > 0 ? value : null })}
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
						<TextArea value={rowLabels.join("\n")} rows={3} onCommit={(text) => onChange({ rowLabels: text.trim() ? text.split("\n").map((line) => line.trim()) : null })} ariaLabel="Statements" placeholder="The staff were helpful…" />
					</Row>
					{rowLabels.length > 0 && <Mm el={el} schema={schema} field="labelWidth" label="Text width" onChange={onChange} fallback={70} max={400} />}
					<Row label="Column headings" help="Optional words above each option, comma separated (e.g. Agree, Neutral).">
						<TextInput
							value={headers.join(", ")}
							onCommit={(text) => {
								const parts = text.split(",").map((part) => part.trim());
								onChange({ optionHeaders: text.trim() ? parts : null });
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
						<NumberStepper value={prop(el, schema, "columns") ? num(el, schema, "columns") : num(el, schema, "questions", 1)} onChange={(columns) => onChange({ columns }, `${el.id}:columns`)} min={1} max={40} ariaLabel="Answers per row" />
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
					<SourceEditor source={sourceOf(el, schema)} onChange={(source) => onChange({ source }, `${el.id}:source`)} knownColumns={knownColumns} id={el.id} />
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
					<TextInput value={str(el, schema, "caption")} onCommit={(caption) => onChange({ caption })} placeholder="None" ariaLabel="Caption" inputRef={textRef} />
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
						<TextArea value={str(el, schema, "text")} rows={6} onCommit={(text) => onChange({ text })} ariaLabel="Instructions text" areaRef={textRef} />
					</Row>
				</Section>
				<Section title="Style">
					<Mm el={el} schema={schema} field="fontSize" label="Size" unit="pt" min={2} max={60} step={0.5} onChange={onChange} />
					<div className="dz-toggles">
						<Toggle el={el} schema={schema} field="bullets" label="Bullets" onChange={onChange} />
						<Toggle el={el} schema={schema} field="markingGuide" label="Correct / wrong marking guide" onChange={onChange} />
					</div>
					<div className="grid-2">
						<Row label="Text colour">
							<ColorField value={(prop(el, schema, "color") as string | null) ?? null} onChange={(color) => onChange({ color })} allowAuto ariaLabel="Text colour" autoLabel="Ink" />
						</Row>
						<Row label="Background">
							<ColorField value={(prop(el, schema, "fill") as string | null) ?? null} onChange={(fill) => onChange({ fill })} allowAuto ariaLabel="Background" autoLabel="None" />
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
					<ColorField value={(prop(el, schema, "color") as string | null) ?? null} onChange={(color) => onChange({ color })} allowAuto ariaLabel="Line colour" autoLabel="Light ink" />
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
						<ColorField value={(prop(el, schema, "fill") as string | null) ?? null} onChange={(fill) => onChange({ fill })} allowAuto ariaLabel="Fill" autoLabel="None" />
					</Row>
					<Row label="Border colour">
						<ColorField value={(prop(el, schema, "color") as string | null) ?? null} onChange={(color) => onChange({ color })} allowAuto ariaLabel="Border colour" autoLabel="Light ink" />
					</Row>
				</div>
				<Toggle el={el} schema={schema} field="dash" label="Dashed border" onChange={onChange} />
				<p className="dz-note">Boxes are decorative. They may sit behind other elements; use “Send to back”.</p>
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
		const current = str(el, schema, "text");
		if (!node) return onChange({ text: `${current}{${token}}` });
		const start = node.selectionStart ?? node.value.length;
		const end = node.selectionEnd ?? start;
		const next = `${node.value.slice(0, start)}{${token}}${node.value.slice(end)}`;
		onChange({ text: next });
		window.requestAnimationFrame(() => {
			node.focus();
			const caret = start + token.length + 2;
			node.setSelectionRange(caret, caret);
		});
	};
	return (
		<>
			<Section>
				<Row label="Text">
					<TextArea value={str(el, schema, "text")} rows={3} onCommit={(text) => onChange({ text })} ariaLabel="Text" areaRef={textRef} />
				</Row>
				<div className="dz-tokens">
					<span className="xsmall muted">Insert</span>
					{[...BUILTIN_TOKENS, ...knownColumns.slice(0, 6)].map((token) => (
						<button key={token} type="button" className="dz-token mono" onMouseDown={(event) => event.preventDefault()} onClick={() => insert(token)} title={BUILTIN_TOKENS.includes(token) ? `Printed per page: ${token}` : `Value of the ${token} column`}>
							{`{${token}}`}
						</button>
					))}
				</div>
				<p className="dz-note">Placeholders are filled per page when printing: a data-list column, or page, pages, copy and serial.</p>
			</Section>
			<Section title="Style">
				<div className="grid-2">
					<Mm el={el} schema={schema} field="fontSize" label="Size" unit="pt" min={2} max={120} step={0.5} onChange={onChange} />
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
					<ColorField value={(prop(el, schema, "color") as string | null) ?? null} onChange={(color) => onChange({ color })} allowAuto ariaLabel="Text colour" autoLabel="Ink" />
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
	const upload = async (file: File | undefined) => {
		if (!file) return;
		setBusy(true);
		try {
			const response = await uploadDesignAsset(file);
			refreshAsset(response.asset);
			const w = num(el, schema, "w", 30);
			const h = response.width > 0 ? Math.max(2, Math.round(((w * response.height) / response.width) * 2) / 2) : num(el, schema, "h", 15);
			onChange({ asset: response.asset, h });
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
					<Button size="sm" variant="ghost" onClick={matchProportions}>
						Match proportions
					</Button>
				)}
			</div>
			<p className="dz-note">PNG, JPG or WEBP up to 12 MB. A transparent PNG prints best. Without an image, a dashed “LOGO” placeholder shows here but nothing prints.</p>
		</Section>
	);
}

// --------------------------------------------------------------- source

export function SourceEditor({ source, onChange, knownColumns, id }: { source: CodeSource; onChange: (source: CodeSource) => void; knownColumns: string[]; id: string }) {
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
					<TextInput value={source.column} onCommit={(column) => onChange({ type: "column", column: column.trim() })} placeholder="Roll" ariaLabel="Column" list={listId} />
					<ColumnSuggestions id={listId} columns={knownColumns} />
				</Row>
			)}
			{source.type === "serial" && (
				<>
					<div className="grid-2">
						<Row label="Prefix">
							<TextInput value={source.prefix} onCommit={(prefix) => onChange({ ...source, prefix })} placeholder="None" ariaLabel="Serial prefix" maxLength={24} />
						</Row>
						<Row label="Start">
							<NumberStepper value={source.start} onChange={(start) => onChange({ ...source, start })} min={0} max={999999999} ariaLabel="Serial start" />
						</Row>
						<Row label="Digits">
							<NumberStepper value={source.digits} onChange={(digits) => onChange({ ...source, digits })} min={1} max={30} ariaLabel="Serial digits" />
						</Row>
						<Row label="Step">
							<NumberStepper value={source.step} onChange={(step) => onChange({ ...source, step })} min={1} max={1000} ariaLabel="Serial step" />
						</Row>
					</div>
					<p className="dz-example">
						<span className="muted">Sheets print</span> <span className="mono">{serialText(source, 0)}</span>, <span className="mono">{serialText(source, 1)}</span>, <span className="mono">{serialText(source, 2)}</span> …
					</p>
				</>
			)}
			{source.type === "static" && (
				<Row label="Text">
					<TextInput value={source.value} onCommit={(value) => onChange({ type: "static", value })} placeholder="e.g. EXAM-2026" ariaLabel="Fixed text" />
				</Row>
			)}
		</div>
	);
}

// --------------------------------------------------------------- layout

function LayoutTab({ el, schema, onChange, layoutEl }: { el: DesignElement; schema: DesignSchema; onChange: Change; layoutEl: LayoutElement | undefined }) {
	const type = el.type;
	const bounds = layoutEl?.bounds;
	const position =
		type === "line" ? (
			<Section title="Ends">
				<div className="grid-2">
					<NumField label="X1" value={el.x} onCommit={(x) => onChange({ x }, `${el.id}:x`)} ariaLabel="Start X" />
					<NumField label="Y1" value={el.y} onCommit={(y) => onChange({ y }, `${el.id}:y`)} ariaLabel="Start Y" />
					<Mm el={el} schema={schema} field="x2" label="X2" onChange={onChange} fallback={el.x + 60} min={-1000} />
					<Mm el={el} schema={schema} field="y2" label="Y2" onChange={onChange} fallback={el.y} min={-1000} />
				</div>
				<p className="dz-note">
					Length {(Math.hypot(num(el, schema, "x2", el.x + 60) - el.x, num(el, schema, "y2", el.y) - el.y)).toFixed(1)} mm · drag an end on the page, hold Shift to keep it straight.
				</p>
			</Section>
		) : (
			<Section title="Position" aside={bounds ? <span className="xsmall muted num">{`${bounds[2].toFixed(1)} × ${bounds[3].toFixed(1)} mm`}</span> : undefined}>
				<div className="grid-2">
					<NumField label="X" value={el.x} onCommit={(x) => onChange({ x }, `${el.id}:x`)} ariaLabel="X position" />
					<NumField label="Y" value={el.y} onCommit={(y) => onChange({ y }, `${el.id}:y`)} ariaLabel="Y position" />
					{["text", "box", "handwriting", "signature", "photo", "image", "instructions", "barcode"].includes(type) && (
						<>
							<Mm el={el} schema={schema} field="w" label="W" onChange={onChange} min={0.5} fallback={40} />
							<Mm el={el} schema={schema} field="h" label="H" onChange={onChange} min={0.5} fallback={10} />
						</>
					)}
					{type === "qr" && <Mm el={el} schema={schema} field="size" label="Size" onChange={onChange} min={5} max={200} fallback={20} />}
				</div>
				<p className="dz-note">Arrow keys nudge 0.5 mm, Shift + arrow 5 mm. Hold Alt while dragging to place freely.</p>
			</Section>
		);

	return (
		<>
			{position}
			{BUBBLE_TYPES.includes(type) && (
				<Section title="Bubbles" aside={<span className="xsmall muted">spacing ≥ bubble + 1.5 mm</span>}>
					<div className="grid-2">
						<Mm el={el} schema={schema} field="bubble" label="⌀" onChange={onChange} min={1} max={40} step={0.1} fallback={5} />
						<Mm el={el} schema={schema} field="pitch" label="↔" onChange={onChange} min={1} max={40} step={0.1} fallback={7} />
						<Mm el={el} schema={schema} field="row" label="↕" onChange={onChange} min={1} max={40} step={0.1} fallback={7} />
						{(MCQ_TYPES.includes(type) || type === "matrix" || type === "numeric") && <Mm el={el} schema={schema} field="blockGap" label="Gap" onChange={onChange} min={0} max={200} fallback={6} />}
					</div>
					<p className="dz-note">⌀ bubble diameter · ↔ spacing across · ↕ spacing down{MCQ_TYPES.includes(type) || type === "matrix" || type === "numeric" ? " · Gap between blocks" : ""}.</p>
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
			<span className="mono small truncate" title={columns.join(", ")}>
				{columnsPreview}
			</span>
		</div>
	) : null;

	if (MCQ_TYPES.includes(type) || type === "matrix") {
		return (
			<Section>
				<Row label="Column prefix" help="Questions are saved as prefix + number, e.g. Q1, Q2.">
					<TextInput value={str(el, schema, "prefix", "Q")} onCommit={(prefix) => onChange({ prefix: prefix.trim() })} ariaLabel="Column prefix" mono maxLength={20} inputRef={nameRef} />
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
						<TextInput value={str(el, schema, "name")} onCommit={(name) => onChange({ name: name.trim() })} ariaLabel="Column name" mono inputRef={nameRef} maxLength={64} />
					</Row>
				) : (
					<Row label="Column prefix" help="Each answer is saved as prefix + number.">
						<TextInput value={str(el, schema, "prefix", "Q")} onCommit={(prefix) => onChange({ prefix: prefix.trim() })} ariaLabel="Column prefix" mono inputRef={nameRef} maxLength={20} />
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
			<TextInput value={str(el, schema, "name")} onCommit={(name) => onChange({ name: name.trim() })} ariaLabel="Column name" mono inputRef={nameRef} maxLength={64} />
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
								<TextInput value={prefill.column} onCommit={(column) => onChange({ prefill: column.trim() ? { ...prefill, column: column.trim() } : null })} ariaLabel="Prefill column" list={listId} />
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
				<Row label="Read with">
					<Segmented
						size="sm"
						value={engine}
						onChange={(next) => onChange(next === "local" && str(el, schema, "charset", "text") === "text" ? { engine: next, charset: guessTextKind(str(el, schema, "name")) } : { engine: next })}
						options={[
							{ value: "gemini", label: "Gemini (most accurate)" },
							{ value: "local", label: "Offline" },
						]}
					/>
				</Row>
				{engine === "local" ? (
					<Row label="Kind of text" help="Limits what the offline reader may return, which removes most misreads. Read on this computer, alongside bubble reading.">
						<SelectInput value={str(el, schema, "charset", "text")} onChange={(charset) => onChange({ charset })} options={TEXT_KINDS} ariaLabel="Kind of text" />
					</Row>
				) : (
					<Row label="Hint" help="Tells the reader what to expect, e.g. “the candidate's full name”.">
						<TextInput value={str(el, schema, "hint")} onCommit={(hint) => onChange({ hint })} placeholder="None" ariaLabel="Hint" maxLength={200} />
					</Row>
				)}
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

export function MultiInspector({ count, onAlign, onDistribute, onDuplicate, onDelete }: { count: number; onAlign: (edge: "left" | "center" | "right" | "top" | "middle" | "bottom") => void; onDistribute: (axis: "x" | "y") => void; onDuplicate: () => void; onDelete: () => void }) {
	return (
		<div className="dz-inspector-body">
			<div className="dz-el-head">
				<span className="dz-el-icon" aria-hidden>
					<span className="num small">{count}</span>
				</span>
				<div className="col grow" style={{ gap: 0 }}>
					<h3>{count} elements</h3>
					<span className="xsmall muted">Shift-click to add or remove</span>
				</div>
			</div>
			<Section title="Align">
				<div className="dz-align-grid">
					<IconButton label="Align left edges" onClick={() => onAlign("left")}>
						<AlignLeft size={17} />
					</IconButton>
					<IconButton label="Align centres" onClick={() => onAlign("center")}>
						<AlignCenterHorizontal size={17} />
					</IconButton>
					<IconButton label="Align right edges" onClick={() => onAlign("right")}>
						<AlignRight size={17} />
					</IconButton>
					<IconButton label="Align top edges" onClick={() => onAlign("top")}>
						<AlignTop size={17} />
					</IconButton>
					<IconButton label="Align middles" onClick={() => onAlign("middle")}>
						<AlignCenterVertical size={17} />
					</IconButton>
					<IconButton label="Align bottom edges" onClick={() => onAlign("bottom")}>
						<AlignBottom size={17} />
					</IconButton>
				</div>
				{count >= 3 && (
					<div className="row wrap">
						<Button size="sm" icon={<Columns size={14} />} onClick={() => onDistribute("x")}>
							Space evenly across
						</Button>
						<Button size="sm" icon={<Rows size={14} />} onClick={() => onDistribute("y")}>
							Space evenly down
						</Button>
					</div>
				)}
			</Section>
			<div className="dz-actions">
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

// =============================================================== page

export function PageSettings({ design, schema, description, onDescription, onChange }: { design: Design; schema: DesignSchema; description: string; onDescription: (value: string) => void; onChange: (patch: Partial<Design>, coalesce?: string) => void }) {
	const page = design.page;
	const sizes = Object.entries(schema.pageSizes);
	const custom = page.size === "custom";
	return (
		<div className="dz-inspector-body">
			<Section title="Paper">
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
						<NumField label="W" value={Number(page.width) || 210} onCommit={(width) => onChange({ page: { ...page, width } }, "page:w")} min={50} max={1200} ariaLabel="Paper width" />
						<NumField label="H" value={Number(page.height) || 297} onCommit={(height) => onChange({ page: { ...page, height } }, "page:h")} min={50} max={1200} ariaLabel="Paper height" />
					</div>
				)}
				<div className="grid-2">
					<NumField label="Margin" value={Number(page.margin)} onCommit={(margin) => onChange({ page: { ...page, margin } }, "page:margin")} min={0} max={50} ariaLabel="Printable margin" />
				</div>
				<p className="dz-note">Most printers cannot print the outer 4–6 mm. Elements outside the margin get a warning.</p>
			</Section>
			<Section title="Corner markers">
				<div className="grid-2">
					<NumField label="Size" value={Number(design.markers.size)} onCommit={(size) => onChange({ markers: { ...design.markers, size } }, "markers:size")} min={4} max={30} ariaLabel="Marker size" />
					<NumField label="Inset" value={Number(design.markers.inset)} onCommit={(inset) => onChange({ markers: { ...design.markers, inset } }, "markers:inset")} min={0} max={60} ariaLabel="Marker inset" />
				</div>
				<p className="dz-note">The four targets let CRATOR straighten every scan. Bubbles and codes must stay inside the dashed frame between them.</p>
			</Section>
			<Section title="Look">
				<div className="grid-2">
					<Row label="Ink">
						<ColorField value={design.theme.ink} onChange={(ink) => ink && onChange({ theme: { ...design.theme, ink } })} ariaLabel="Ink colour" />
					</Row>
					<Row label="Accent">
						<ColorField value={design.theme.accent} onChange={(accent) => accent && onChange({ theme: { ...design.theme, accent } })} ariaLabel="Accent colour" />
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
				<TextArea value={description} onCommit={onDescription} rows={3} ariaLabel="Description" placeholder="What this sheet is for (shown in the template library)" />
			</Section>
		</div>
	);
}

// =============================================================== lists

export function LayersList({ design, schema, selection, issues, onSelect, onHover }: { design: Design; schema: DesignSchema; selection: string[]; issues: Map<string, { errors: LintItem[]; warnings: LintItem[] }>; onSelect: (id: string, additive: boolean) => void; onHover: (id: string | null) => void }) {
	const items = [...design.elements].reverse();
	if (!items.length) return <p className="dz-empty-note">Nothing on the sheet yet. Add elements from the left rail.</p>;
	return (
		<ul className="dz-layers" onMouseLeave={() => onHover(null)}>
			{items.map((el) => {
				const entry = issues.get(el.id);
				return (
					<li key={el.id}>
						<button type="button" className="dz-layer" aria-pressed={selection.includes(el.id)} onClick={(event) => onSelect(el.id, event.shiftKey || event.ctrlKey || event.metaKey)} onMouseEnter={() => onHover(el.id)} onFocus={() => onHover(el.id)} onBlur={() => onHover(null)}>
							<span className="dz-layer-icon">
								<TypeIcon type={el.type} size={15} />
							</span>
							<span className="col grow" style={{ gap: 0 }}>
								<span className="truncate">{elementName(el, schema)}</span>
								{elementName(el, schema) !== typeLabel(el.type) && <span className="xsmall muted truncate">{typeLabel(el.type)}</span>}
							</span>
							{entry?.errors.length ? <span className="dz-dot error" title={`${entry.errors.length} error(s)`} /> : entry?.warnings.length ? <span className="dz-dot warning" title={`${entry.warnings.length} warning(s)`} /> : null}
						</button>
					</li>
				);
			})}
		</ul>
	);
}

export function IssuesList({ lint, design, schema, onSelect }: { lint: LintItem[]; design: Design; schema: DesignSchema; onSelect: (id: string) => void }) {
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
	return (
		<div className="dz-issues">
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
								return (
									<li key={index}>
										{el ? (
											<button type="button" className={`dz-issue-item ${level}`} onClick={() => onSelect(el.id)}>
												{content}
											</button>
										) : (
											<div className={`dz-issue-item ${level} static`}>{content}</div>
										)}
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

