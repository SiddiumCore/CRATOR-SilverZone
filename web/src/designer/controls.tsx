import { KeyboardEvent, ReactNode, useEffect, useId, useRef, useState } from "react";
import { Plus, X } from "@phosphor-icons/react";

// ------------------------------------------------------------------- text

export function TextInput({
	value,
	onCommit,
	placeholder,
	ariaLabel,
	mono,
	id,
	inputRef,
	maxLength,
	list,
}: {
	value: string;
	onCommit: (value: string) => void;
	placeholder?: string;
	ariaLabel?: string;
	mono?: boolean;
	id?: string;
	inputRef?: React.Ref<HTMLInputElement>;
	maxLength?: number;
	list?: string;
}) {
	const [draft, setDraft] = useState(value);
	useEffect(() => setDraft(value), [value]);
	return (
		<input
			ref={inputRef}
			id={id}
			className={`input sm ${mono ? "mono" : ""}`}
			value={draft}
			placeholder={placeholder}
			aria-label={ariaLabel}
			maxLength={maxLength}
			list={list}
			onChange={(event) => setDraft(event.target.value)}
			onBlur={() => draft !== value && onCommit(draft)}
			onKeyDown={(event) => {
				if (event.key === "Enter") (event.target as HTMLInputElement).blur();
				if (event.key === "Escape") {
					setDraft(value);
					event.stopPropagation();
				}
			}}
		/>
	);
}

export function TextArea({ value, onCommit, rows = 4, ariaLabel, placeholder, id, areaRef, mono }: { value: string; onCommit: (value: string) => void; rows?: number; ariaLabel?: string; placeholder?: string; id?: string; areaRef?: React.Ref<HTMLTextAreaElement>; mono?: boolean }) {
	const [draft, setDraft] = useState(value);
	useEffect(() => setDraft(value), [value]);
	return (
		<textarea
			ref={areaRef}
			id={id}
			className={`textarea dz-textarea ${mono ? "mono" : ""}`}
			rows={rows}
			value={draft}
			aria-label={ariaLabel}
			placeholder={placeholder}
			onChange={(event) => setDraft(event.target.value)}
			onBlur={() => draft !== value && onCommit(draft)}
			onKeyDown={(event) => {
				if (event.key === "Escape") {
					setDraft(value);
					event.stopPropagation();
				}
				if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) (event.target as HTMLTextAreaElement).blur();
			}}
		/>
	);
}

// ----------------------------------------------------------------- numbers

/**
 * Compact numeric input with a unit, arrow-key stepping (Shift = ×10) and a
 * scrubbable label: drag the label left/right to change the value.
 */
export function NumField({
	label,
	value,
	onCommit,
	unit = "mm",
	step = 0.5,
	min = -1000,
	max = 2000,
	decimals = 2,
	ariaLabel,
	disabled,
	placeholder,
}: {
	label: ReactNode;
	value: number | null;
	onCommit: (value: number) => void;
	unit?: string;
	step?: number;
	min?: number;
	max?: number;
	decimals?: number;
	ariaLabel?: string;
	disabled?: boolean;
	placeholder?: string;
}) {
	const id = useId();
	const format = (input: number | null) => (input === null || !Number.isFinite(input) ? "" : String(Number(input.toFixed(decimals))));
	const [draft, setDraft] = useState(format(value));
	const scrub = useRef<{ x: number; start: number; moved: boolean } | null>(null);
	useEffect(() => setDraft(format(value)), [value]); // eslint-disable-line react-hooks/exhaustive-deps
	const clamp = (input: number) => Math.min(max, Math.max(min, Number(input.toFixed(decimals))));
	const commit = (raw: string) => {
		const parsed = Number(raw.replace(",", "."));
		if (raw.trim() !== "" && Number.isFinite(parsed)) {
			const next = clamp(parsed);
			setDraft(format(next));
			if (next !== value) onCommit(next);
		} else setDraft(format(value));
	};
	const bump = (direction: number, big: boolean) => {
		const base = value ?? 0;
		const next = clamp(base + direction * step * (big ? 10 : 1));
		setDraft(format(next));
		onCommit(next);
	};
	return (
		<div className={`dz-num ${disabled ? "disabled" : ""}`}>
			<label
				htmlFor={id}
				className="dz-num-label"
				onPointerDown={(event) => {
					if (disabled || value === null) return;
					(event.target as HTMLElement).setPointerCapture(event.pointerId);
					scrub.current = { x: event.clientX, start: value, moved: false };
				}}
				onPointerMove={(event) => {
					const state = scrub.current;
					if (!state) return;
					const delta = Math.round((event.clientX - state.x) / 4);
					if (!delta && !state.moved) return;
					state.moved = true;
					const next = clamp(state.start + delta * step * (event.shiftKey ? 10 : 1));
					setDraft(format(next));
				}}
				onPointerUp={(event) => {
					const state = scrub.current;
					scrub.current = null;
					if (!state?.moved) return;
					event.preventDefault();
					commit(draft);
				}}
			>
				{label}
			</label>
			<input
				id={id}
				className="dz-num-input num"
				inputMode="decimal"
				value={draft}
				disabled={disabled}
				placeholder={placeholder}
				aria-label={ariaLabel}
				onChange={(event) => setDraft(event.target.value)}
				onBlur={(event) => commit(event.target.value)}
				onKeyDown={(event: KeyboardEvent<HTMLInputElement>) => {
					if (event.key === "Enter") commit((event.target as HTMLInputElement).value);
					else if (event.key === "ArrowUp" || event.key === "ArrowDown") {
						event.preventDefault();
						bump(event.key === "ArrowUp" ? 1 : -1, event.shiftKey);
					} else if (event.key === "Escape") {
						setDraft(format(value));
						event.stopPropagation();
					}
				}}
			/>
			{unit && <span className="dz-num-unit">{unit}</span>}
		</div>
	);
}

// ------------------------------------------------------------------ colour

export function ColorField({ value, onChange, allowAuto, autoLabel = "Auto", ariaLabel }: { value: string | null; onChange: (value: string | null) => void; allowAuto?: boolean; autoLabel?: string; ariaLabel: string }) {
	const [draft, setDraft] = useState(value ?? "");
	useEffect(() => setDraft(value ?? ""), [value]);
	const commit = (raw: string) => {
		const text = raw.trim().replace(/^#?/, "#").toUpperCase();
		if (/^#[0-9A-F]{6}$/.test(text)) {
			if (text !== value) onChange(text);
		} else if (!raw.trim() && allowAuto) onChange(null);
		else setDraft(value ?? "");
	};
	return (
		<div className="dz-color">
			<label className={`dz-swatch ${value ? "" : "auto"}`} style={value ? { background: value } : undefined} title="Pick a colour">
				<input type="color" aria-label={ariaLabel} value={value ?? "#1F2937"} onChange={(event) => onChange(event.target.value.toUpperCase())} />
			</label>
			<input
				className="input sm mono dz-color-text"
				value={draft}
				placeholder={allowAuto ? autoLabel : "#000000"}
				aria-label={`${ariaLabel} hex`}
				onChange={(event) => setDraft(event.target.value)}
				onBlur={(event) => commit(event.target.value)}
				onKeyDown={(event) => event.key === "Enter" && commit((event.target as HTMLInputElement).value)}
			/>
			{allowAuto && value && (
				<button type="button" className="icon-btn sm" aria-label={`Reset ${ariaLabel.toLowerCase()} to automatic`} data-tip={autoLabel} onClick={() => onChange(null)}>
					<X size={13} />
				</button>
			)}
		</div>
	);
}

// ------------------------------------------------------------------- chips

/** Ordered list of short values (bubble options) as removable chips plus an add box. */
export function ChipsField({ values, onChange, ariaLabel, presets, maxLength = 12 }: { values: string[]; onChange: (values: string[]) => void; ariaLabel: string; presets?: Array<{ label: string; values: string[] }>; maxLength?: number }) {
	const [draft, setDraft] = useState("");
	const [error, setError] = useState<string | null>(null);
	const add = (raw: string) => {
		const parts = raw
			.split(/[,\s]+/)
			.map((part) => part.trim())
			.filter(Boolean);
		if (!parts.length) return;
		const next = [...values];
		for (const part of parts) {
			if (next.includes(part)) {
				setError(`"${part}" is already in the list`);
				continue;
			}
			next.push(part.slice(0, maxLength));
		}
		setDraft("");
		if (next.length !== values.length) {
			setError(null);
			onChange(next);
		}
	};
	return (
		<div className="col" style={{ gap: 6 }}>
			<div className="dz-chips" role="list" aria-label={ariaLabel}>
				{values.map((value, index) => (
					<span key={`${value}-${index}`} className="dz-chip" role="listitem">
						<span className="mono">{value}</span>
						<button type="button" aria-label={`Remove ${value}`} disabled={values.length <= 1} onClick={() => onChange(values.filter((_, i) => i !== index))}>
							<X size={11} weight="bold" />
						</button>
					</span>
				))}
				<span className="dz-chip-add">
					<Plus size={12} />
					<input
						value={draft}
						aria-label={`Add to ${ariaLabel.toLowerCase()}`}
						placeholder="Add"
						onChange={(event) => {
							setError(null);
							if (/[,\s]$/.test(event.target.value)) add(event.target.value);
							else setDraft(event.target.value);
						}}
						onBlur={() => draft && add(draft)}
						onKeyDown={(event) => {
							if (event.key === "Enter") {
								event.preventDefault();
								add(draft);
							}
							if (event.key === "Backspace" && !draft && values.length > 1) onChange(values.slice(0, -1));
						}}
					/>
				</span>
			</div>
			{error && <span className="field-error">{error}</span>}
			{presets && presets.length > 0 && (
				<div className="preset-row">
					{presets.map((preset) => (
						<button key={preset.label} type="button" className="chip" aria-pressed={preset.values.join("|") === values.join("|")} onClick={() => onChange(preset.values)}>
							{preset.label}
						</button>
					))}
				</div>
			)}
		</div>
	);
}

// -------------------------------------------------------------------- tabs

export function Tabs<T extends string>({ value, onChange, tabs, ariaLabel, variant = "line" }: { value: T; onChange: (value: T) => void; tabs: Array<{ value: T; label: ReactNode; badge?: ReactNode }>; ariaLabel: string; variant?: "line" | "pill" }) {
	const refs = useRef<Array<HTMLButtonElement | null>>([]);
	const onKey = (event: KeyboardEvent<HTMLButtonElement>, index: number) => {
		if (event.key !== "ArrowRight" && event.key !== "ArrowLeft") return;
		event.preventDefault();
		const next = (index + (event.key === "ArrowRight" ? 1 : -1) + tabs.length) % tabs.length;
		refs.current[next]?.focus();
		onChange(tabs[next].value);
	};
	return (
		<div className={`dz-tabs ${variant}`} role="tablist" aria-label={ariaLabel}>
			{tabs.map((tab, index) => (
				<button
					key={tab.value}
					ref={(node) => (refs.current[index] = node)}
					type="button"
					role="tab"
					aria-selected={tab.value === value}
					tabIndex={tab.value === value ? 0 : -1}
					onClick={() => onChange(tab.value)}
					onKeyDown={(event) => onKey(event, index)}
				>
					{tab.label}
					{tab.badge}
				</button>
			))}
		</div>
	);
}

// ------------------------------------------------------------------ layout

export function Section({ title, children, aside }: { title?: ReactNode; children: ReactNode; aside?: ReactNode }) {
	return (
		<section className="dz-section">
			{(title || aside) && (
				<header className="dz-section-head">
					{title && <h4>{title}</h4>}
					{aside}
				</header>
			)}
			{children}
		</section>
	);
}

export function Row({ label, children, help, htmlFor }: { label: ReactNode; children: ReactNode; help?: ReactNode; htmlFor?: string }) {
	return (
		<div className="dz-row">
			<label className="dz-row-label" htmlFor={htmlFor}>
				{label}
			</label>
			<div className="dz-row-control">{children}</div>
			{help && <div className="dz-row-help">{help}</div>}
		</div>
	);
}

export function SelectInput<T extends string>({ value, onChange, options, ariaLabel, id }: { value: T; onChange: (value: T) => void; options: Array<{ value: T; label: string }>; ariaLabel?: string; id?: string }) {
	return (
		<select id={id} className="select sm" value={value} aria-label={ariaLabel} onChange={(event) => onChange(event.target.value as T)}>
			{options.map((option) => (
				<option key={option.value} value={option.value}>
					{option.label}
				</option>
			))}
		</select>
	);
}
