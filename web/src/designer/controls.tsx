import { KeyboardEvent, ReactNode, useCallback, useEffect, useId, useRef, useState } from "react";
import { CaretDown, CaretUp, Minus, Plus, X } from "@phosphor-icons/react";

// ------------------------------------------------------------- live edits

/** Pause after the last keystroke before typed text applies to the sheet. */
const LIVE_DELAY = 300;

let sessionCount = 0;

/**
 * Coalesce key for one visit to a control. Everything typed, stepped or
 * scrubbed while the control keeps the focus is one undo step: the designer
 * merges commits that carry the same `edit:` key however long the visit lasts.
 */
export const newEditSession = () => `edit:${++sessionCount}`;

/**
 * Shared behaviour of the designer's text and number boxes. The value applies
 * while typing (after a short pause), on Enter and when the box loses focus;
 * Esc puts back what the box held when it was focused. While the box has the
 * focus its text belongs to the user: outside updates (the designer echoing a
 * trimmed name, a clamped number) show once the box is left.
 */
function useLiveText(shown: string, apply: (text: string, session: string) => void) {
	const [draft, setDraft] = useState(shown);
	const [visits, setVisits] = useState(0);
	const focused = useRef(false);
	const pending = useRef<string | null>(null);
	const timer = useRef<number | undefined>(undefined);
	const atFocus = useRef(shown);
	const session = useRef(newEditSession());
	const applyRef = useRef(apply);
	applyRef.current = apply;
	const shownRef = useRef(shown);
	shownRef.current = shown;

	// Undo, another control or a drag on the page: follow at once unless typing here.
	useEffect(() => {
		if (!focused.current) setDraft(shown);
	}, [shown, visits]);
	// Leaving mid-pause (the panel switched element): what was typed still applies.
	useEffect(
		() => () => {
			window.clearTimeout(timer.current);
			if (pending.current !== null) applyRef.current(pending.current, session.current);
		},
		[],
	);

	const flush = useCallback(() => {
		window.clearTimeout(timer.current);
		const text = pending.current;
		pending.current = null;
		if (text !== null) applyRef.current(text, session.current);
	}, []);

	return {
		draft,
		change(text: string) {
			setDraft(text);
			pending.current = text;
			window.clearTimeout(timer.current);
			timer.current = window.setTimeout(flush, LIVE_DELAY);
		},
		flush,
		/** Esc: the text the box had when it was focused, applied again. */
		revert() {
			window.clearTimeout(timer.current);
			pending.current = null;
			setDraft(atFocus.current);
			if (atFocus.current !== shownRef.current) applyRef.current(atFocus.current, session.current);
		},
		/** Text typed but not applied yet (the short pause is still running), else null. */
		pendingText() {
			return pending.current;
		},
		/** Apply at once within this visit (arrow-key steps, scrubbing). */
		applyNow(text: string) {
			window.clearTimeout(timer.current);
			pending.current = null;
			// Unfocused (step arrows, scrubbing) the box shows what the sheet took, which may be a kept-inside value.
			if (focused.current) setDraft(text);
			applyRef.current(text, session.current);
		},
		/** A new undo step for a gesture that does not focus the box (scrubbing the label). */
		startSession() {
			flush();
			session.current = newEditSession();
		},
		onFocus() {
			focused.current = true;
			atFocus.current = shownRef.current;
			session.current = newEditSession();
		},
		onBlur() {
			flush();
			focused.current = false;
			setVisits((count) => count + 1);
		},
	};
}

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
	disabled,
}: {
	value: string;
	/** `session` merges every commit of one visit to the box into one undo step. */
	onCommit: (value: string, session?: string) => void;
	placeholder?: string;
	ariaLabel?: string;
	mono?: boolean;
	id?: string;
	inputRef?: React.Ref<HTMLInputElement>;
	maxLength?: number;
	list?: string;
	disabled?: boolean;
}) {
	const valueRef = useRef(value);
	valueRef.current = value;
	const live = useLiveText(value, (text, session) => {
		if (text !== valueRef.current) onCommit(text, session);
	});
	return (
		<input
			ref={inputRef}
			id={id}
			className={`input sm ${mono ? "mono" : ""}`}
			value={live.draft}
			placeholder={placeholder}
			aria-label={ariaLabel}
			maxLength={maxLength}
			list={list}
			disabled={disabled}
			onFocus={live.onFocus}
			onChange={(event) => live.change(event.target.value)}
			onBlur={live.onBlur}
			onKeyDown={(event) => {
				if (event.key === "Enter") {
					live.flush();
					event.currentTarget.blur();
				}
				if (event.key === "Escape") {
					event.stopPropagation();
					live.revert();
					event.currentTarget.blur();
				}
			}}
		/>
	);
}

export function TextArea({
	value,
	onCommit,
	rows = 4,
	ariaLabel,
	placeholder,
	id,
	areaRef,
	mono,
}: {
	value: string;
	onCommit: (value: string, session?: string) => void;
	rows?: number;
	ariaLabel?: string;
	placeholder?: string;
	id?: string;
	areaRef?: React.Ref<HTMLTextAreaElement>;
	mono?: boolean;
}) {
	const valueRef = useRef(value);
	valueRef.current = value;
	const live = useLiveText(value, (text, session) => {
		if (text !== valueRef.current) onCommit(text, session);
	});
	return (
		<textarea
			ref={areaRef}
			id={id}
			className={`textarea dz-textarea ${mono ? "mono" : ""}`}
			rows={rows}
			value={live.draft}
			aria-label={ariaLabel}
			placeholder={placeholder}
			onFocus={live.onFocus}
			onChange={(event) => live.change(event.target.value)}
			onBlur={live.onBlur}
			onKeyDown={(event) => {
				if (event.key === "Escape") {
					event.stopPropagation();
					live.revert();
					event.currentTarget.blur();
				}
				if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) {
					live.flush();
					event.currentTarget.blur();
				}
			}}
		/>
	);
}

/**
 * Type `text` at the caret of a text box as if the user had typed it, so it
 * goes through the box's own live-edit path (one undo step with the typing
 * around it) and the caret ends up after it.
 */
export function insertAtCaret(node: HTMLInputElement | HTMLTextAreaElement, text: string) {
	if (document.activeElement !== node) node.focus();
	const start = node.selectionStart ?? node.value.length;
	const end = node.selectionEnd ?? start;
	const next = `${node.value.slice(0, start)}${text}${node.value.slice(end)}`;
	const setter = Object.getOwnPropertyDescriptor(Object.getPrototypeOf(node), "value")?.set;
	setter?.call(node, next);
	node.dispatchEvent(new Event("input", { bubbles: true }));
	const caret = start + text.length;
	node.setSelectionRange(caret, caret);
}

// ----------------------------------------------------------------- numbers

/** Press-and-hold on a step arrow: the first repeat after this pause, then one step per interval. */
const HOLD_DELAY = 420;
const HOLD_EVERY = 70;
/** Arrow clicks closer together than this are one run (one undo step) when the box is not being typed in. */
const ARROW_RUN = 1200;

/**
 * Compact numeric input with a unit, up/down step arrows (press and hold to
 * repeat, Shift = ×10), arrow-key stepping (Shift = ×10) and a scrubbable
 * label: drag the label left/right to change the value live. A typed value
 * beyond min/max snaps to the limit; `limitNote` says why while typing.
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
	tip,
	tipDesc,
	tipSide,
	className = "",
	arrows = true,
	limitNote,
}: {
	label: ReactNode;
	value: number | null;
	onCommit: (value: number, session?: string) => void;
	unit?: string;
	step?: number;
	min?: number;
	max?: number;
	decimals?: number;
	ariaLabel?: string;
	disabled?: boolean;
	placeholder?: string;
	tip?: string;
	tipDesc?: string;
	tipSide?: "top" | "bottom" | "left" | "right";
	className?: string;
	/** Up/down step buttons at the right end (on by default). */
	arrows?: boolean;
	/** Short notes shown when a typed value is below `min` or above `max` (it snaps to the limit). */
	limitNote?: { min?: string; max?: string };
}) {
	const id = useId();
	const format = (input: number | null) => (input === null || !Number.isFinite(input) ? "" : String(Number(input.toFixed(decimals))));
	const clamp = (input: number) => Math.min(max, Math.max(min, Number(input.toFixed(decimals))));
	const valueRef = useRef(value);
	valueRef.current = value;
	const [note, setNote] = useState<string | null>(null);
	const noteTimer = useRef<number | undefined>(undefined);
	const showNote = (text: string | null) => {
		window.clearTimeout(noteTimer.current);
		setNote(text);
		if (text) noteTimer.current = window.setTimeout(() => setNote(null), 3200);
	};
	const live = useLiveText(format(value), (text, session) => {
		const parsed = Number(text.replace(",", "."));
		if (text.trim() === "" || !Number.isFinite(parsed)) return;
		const next = clamp(parsed);
		if (limitNote) showNote(parsed < min ? (limitNote.min ?? null) : parsed > max ? (limitNote.max ?? null) : null);
		if (next !== valueRef.current) onCommit(next, session);
	});
	const scrub = useRef<{ x: number; start: number; last: number; moved: boolean } | null>(null);
	const scrubbed = useRef(false);
	const inputRef = useRef<HTMLInputElement>(null);
	const hold = useRef<{ timer?: number; interval?: number }>({});
	const lastArrow = useRef(0);
	/** Steps start from what is typed but not applied yet, else from the current value. */
	const base = () => {
		const text = live.pendingText();
		const parsed = text === null ? NaN : Number(text.replace(",", "."));
		return text !== null && text.trim() !== "" && Number.isFinite(parsed) ? clamp(parsed) : (valueRef.current ?? Math.max(0, min));
	};
	const bump = (direction: number, big: boolean) => live.applyNow(format(clamp(base() + direction * step * (big ? 10 : 1))));
	const stopHold = () => {
		window.clearTimeout(hold.current.timer);
		window.clearInterval(hold.current.interval);
		hold.current = {};
	};
	useEffect(
		() => () => {
			stopHold();
			window.clearTimeout(noteTimer.current);
		},
		[],
	);
	const pressArrow = (direction: 1 | -1, event: React.PointerEvent<HTMLButtonElement>) => {
		if (event.button !== 0 || disabled) return;
		// Keep the focus where it is: steps made while typing stay in that visit's undo step.
		event.preventDefault();
		stopHold();
		if (document.activeElement !== inputRef.current && Date.now() - lastArrow.current > ARROW_RUN) live.startSession();
		lastArrow.current = Date.now();
		bump(direction, event.shiftKey);
		const big = event.shiftKey;
		hold.current.timer = window.setTimeout(() => {
			hold.current.interval = window.setInterval(() => {
				lastArrow.current = Date.now();
				bump(direction, big);
			}, HOLD_EVERY);
		}, HOLD_DELAY);
	};
	const current = value ?? Math.max(0, min);
	const fieldLabel = ariaLabel ?? (typeof label === "string" ? label : "value");
	return (
		<div className={`dz-num ${disabled ? "disabled" : ""} ${arrows ? "has-steps" : ""} ${className}`} data-tip={tip} data-tip-desc={tipDesc} data-tip-side={tipSide}>
			<label
				htmlFor={id}
				className="dz-num-label"
				onPointerDown={(event) => {
					if (disabled || value === null || event.button !== 0) return;
					(event.target as HTMLElement).setPointerCapture(event.pointerId);
					scrub.current = { x: event.clientX, start: value, last: value, moved: false };
					scrubbed.current = false;
					live.startSession();
				}}
				onPointerMove={(event) => {
					const state = scrub.current;
					if (!state) return;
					const delta = Math.round((event.clientX - state.x) / 4);
					if (!delta && !state.moved) return;
					state.moved = true;
					const next = clamp(state.start + delta * step * (event.shiftKey ? 10 : 1));
					if (next === state.last) return;
					state.last = next;
					live.applyNow(format(next));
				}}
				onPointerUp={() => {
					scrubbed.current = Boolean(scrub.current?.moved);
					scrub.current = null;
				}}
				onPointerCancel={() => (scrub.current = null)}
				onClick={(event) => {
					// A scrub ends with a click on the label: do not jump into the box.
					if (scrubbed.current) event.preventDefault();
					scrubbed.current = false;
				}}
			>
				{label}
			</label>
			<input
				ref={inputRef}
				id={id}
				className="dz-num-input num"
				inputMode="decimal"
				value={live.draft}
				disabled={disabled}
				placeholder={placeholder}
				aria-label={ariaLabel}
				onFocus={live.onFocus}
				onChange={(event) => live.change(event.target.value)}
				onBlur={() => {
					live.onBlur();
					showNote(null);
				}}
				onKeyDown={(event: KeyboardEvent<HTMLInputElement>) => {
					if (event.key === "Enter") {
						live.flush();
						event.currentTarget.blur();
					} else if (event.key === "ArrowUp" || event.key === "ArrowDown") {
						event.preventDefault();
						bump(event.key === "ArrowUp" ? 1 : -1, event.shiftKey);
					} else if (event.key === "Escape") {
						event.stopPropagation();
						live.revert();
						event.currentTarget.blur();
					}
				}}
			/>
			{unit && <span className="dz-num-unit">{unit}</span>}
			{arrows && (
				<span className="dz-num-steps">
					{([1, -1] as const).map((direction) => (
						<button
							key={direction}
							type="button"
							tabIndex={-1}
							aria-label={`${direction > 0 ? "Increase" : "Decrease"} ${fieldLabel}`}
							disabled={disabled || (direction > 0 ? current >= max : current <= min)}
							onPointerDown={(event) => pressArrow(direction, event)}
							onMouseDown={(event) => event.preventDefault()}
							onPointerUp={stopHold}
							onPointerLeave={stopHold}
							onPointerCancel={stopHold}
							onClick={(event) => {
								// A click without a pointer press (assistive technology) steps once.
								if (event.detail === 0) bump(direction, event.shiftKey);
							}}
						>
							{direction > 0 ? <CaretUp size={9} weight="bold" /> : <CaretDown size={9} weight="bold" />}
						</button>
					))}
				</span>
			)}
			{note && (
				<span className="dz-num-note" role="status">
					{note}
				</span>
			)}
		</div>
	);
}

/** Whole-number stepper (counts: questions, digits, boxes) that applies while typing. */
export function StepperField({
	value,
	onCommit,
	min = 0,
	max = 9999,
	step = 1,
	ariaLabel,
	disabled,
}: {
	value: number;
	/** Typing passes its visit's session; the − / + buttons pass none (the caller's own key merges a run of clicks). */
	onCommit: (value: number, session?: string) => void;
	min?: number;
	max?: number;
	step?: number;
	ariaLabel?: string;
	disabled?: boolean;
}) {
	const clamp = (input: number) => Math.min(max, Math.max(min, Math.round(input)));
	const valueRef = useRef(value);
	valueRef.current = value;
	const live = useLiveText(String(value), (text, session) => {
		const parsed = Number(text);
		if (text.trim() === "" || !Number.isFinite(parsed)) return;
		const next = clamp(parsed);
		if (next !== valueRef.current) onCommit(next, session);
	});
	return (
		<div className={`number-input ${disabled ? "disabled" : ""}`}>
			<button type="button" aria-label="Decrease" tabIndex={-1} onClick={() => onCommit(clamp(value - step))} disabled={disabled || value <= min}>
				<Minus size={12} weight="bold" />
			</button>
			<input
				aria-label={ariaLabel}
				value={live.draft}
				disabled={disabled}
				inputMode="numeric"
				onFocus={live.onFocus}
				onChange={(event) => live.change(event.target.value)}
				onBlur={live.onBlur}
				onKeyDown={(event) => {
					if (event.key === "Enter") {
						live.flush();
						event.currentTarget.blur();
					} else if (event.key === "ArrowUp" || event.key === "ArrowDown") {
						event.preventDefault();
						live.applyNow(String(clamp(valueRef.current + (event.key === "ArrowUp" ? step : -step) * (event.shiftKey ? 10 : 1))));
					} else if (event.key === "Escape") {
						event.stopPropagation();
						live.revert();
						event.currentTarget.blur();
					}
				}}
			/>
			<button type="button" aria-label="Increase" tabIndex={-1} onClick={() => onCommit(clamp(value + step))} disabled={disabled || value >= max}>
				<Plus size={12} weight="bold" />
			</button>
		</div>
	);
}

// ------------------------------------------------------------------ colour

export function ColorField({
	value,
	onChange,
	allowAuto,
	autoLabel = "Auto",
	ariaLabel,
}: {
	value: string | null;
	onChange: (value: string | null, session?: string) => void;
	allowAuto?: boolean;
	autoLabel?: string;
	ariaLabel: string;
}) {
	const valueRef = useRef(value);
	valueRef.current = value;
	const picker = useRef(newEditSession());
	const live = useLiveText(value ?? "", (raw, session) => {
		if (!raw.trim()) {
			if (allowAuto && valueRef.current !== null) onChange(null, session);
			return;
		}
		const text = raw.trim().replace(/^#?/, "#").toUpperCase();
		if (/^#[0-9A-F]{6}$/.test(text) && text !== valueRef.current) onChange(text, session);
	});
	return (
		<div className="dz-color">
			<label className={`dz-swatch ${value ? "" : "auto"}`} style={value ? { background: value } : undefined} data-tip="Pick a colour">
				<input
					type="color"
					aria-label={ariaLabel}
					value={value ?? "#1F2937"}
					// One undo step per visit to the colour picker, however far the colour is dragged.
					onFocus={() => (picker.current = newEditSession())}
					onClick={() => (picker.current = newEditSession())}
					onChange={(event) => onChange(event.target.value.toUpperCase(), picker.current)}
				/>
			</label>
			<input
				className="input sm mono dz-color-text"
				value={live.draft}
				placeholder={allowAuto ? autoLabel : "#000000"}
				aria-label={`${ariaLabel} hex`}
				onFocus={live.onFocus}
				onChange={(event) => live.change(event.target.value)}
				onBlur={live.onBlur}
				onKeyDown={(event) => {
					if (event.key === "Enter") {
						live.flush();
						event.currentTarget.blur();
					}
					if (event.key === "Escape") {
						event.stopPropagation();
						live.revert();
						event.currentTarget.blur();
					}
				}}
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
							if (event.key === "Escape" && draft) {
								event.stopPropagation();
								setDraft("");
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
