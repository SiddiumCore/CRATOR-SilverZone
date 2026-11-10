import {
	ButtonHTMLAttributes,
	createContext,
	ReactNode,
	useCallback,
	useContext,
	useEffect,
	useId,
	useLayoutEffect,
	useRef,
	useState,
} from "react";
import { ArrowCounterClockwise, CheckCircle, Info, Minus, Plus, WarningCircle, X, XCircle } from "@phosphor-icons/react";
import { createPortal } from "react-dom";
import { useApp } from "../lib/store";
import { useFolderWindowOpen } from "../lib/folderWindow";

type Size = "sm" | "md" | "lg";

// ------------------------------------------------------------------ buttons

export function Button({
	variant = "default",
	size = "md",
	loading = false,
	icon,
	block,
	children,
	className = "",
	disabled,
	...rest
}: ButtonHTMLAttributes<HTMLButtonElement> & {
	variant?: "default" | "primary" | "ghost" | "subtle" | "danger" | "danger-solid";
	size?: Size;
	loading?: boolean;
	icon?: ReactNode;
	block?: boolean;
}) {
	const classes = ["btn", variant !== "default" ? variant : "", size !== "md" ? size : "", block ? "block" : "", className]
		.filter(Boolean)
		.join(" ");
	return (
		// `disabled` is taken out of `rest`: spread after it, a caller's disabled={false} re-enabled a busy button (inspection W1).
		<button type="button" className={classes} {...rest} disabled={disabled || loading} aria-busy={loading || undefined}>
			{loading ? <span className="spinner" aria-hidden /> : icon}
			{children}
		</button>
	);
}

export function IconButton({
	label,
	tipSide,
	size = "md",
	active,
	children,
	className = "",
	...rest
}: ButtonHTMLAttributes<HTMLButtonElement> & { label: string; tipSide?: "top" | "bottom" | "right"; size?: "sm" | "md"; active?: boolean }) {
	return (
		<button
			type="button"
			className={`icon-btn ${size === "sm" ? "sm" : ""} ${active ? "active" : ""} ${className}`}
			aria-label={label}
			data-tip={label}
			data-tip-side={tipSide}
			{...rest}
		>
			{children}
		</button>
	);
}

// ------------------------------------------------------------------- fields

export function Field({ label, help, error, children, htmlFor, action }: { label?: ReactNode; help?: ReactNode; error?: ReactNode; children: ReactNode; htmlFor?: string; action?: ReactNode }) {
	return (
		<div className="field">
			{(label || action) && (
				<div className="row between">
					{label && (
						<label className="field-label" htmlFor={htmlFor}>
							{label}
						</label>
					)}
					{action}
				</div>
			)}
			{children}
			{error ? <div className="field-error">{error}</div> : help ? <div className="field-help">{help}</div> : null}
		</div>
	);
}

export function Switch({ checked, onChange, label, disabled, description }: { checked: boolean; onChange: (value: boolean) => void; label?: ReactNode; disabled?: boolean; description?: ReactNode }) {
	const id = useId();
	return (
		<label className="switch" htmlFor={id} style={{ alignItems: description ? "flex-start" : "center" }}>
			<input id={id} type="checkbox" role="switch" checked={checked} disabled={disabled} onChange={(event) => onChange(event.target.checked)} />
			<span className="track" aria-hidden style={description ? { marginTop: 2 } : undefined} />
			{(label || description) && (
				<span className="col" style={{ gap: 2 }}>
					{label && <span>{label}</span>}
					{description && <span className="field-help">{description}</span>}
				</span>
			)}
		</label>
	);
}

export function BubbleCheck({ checked, onChange, label, square, disabled, name, type = "checkbox" }: { checked: boolean; onChange: (value: boolean) => void; label?: ReactNode; square?: boolean; disabled?: boolean; name?: string; type?: "checkbox" | "radio" }) {
	return (
		<label className={`bubble-check ${square ? "square" : ""}`}>
			<input type={type} name={name} checked={checked} disabled={disabled} onChange={(event) => onChange(event.target.checked)} />
			<span className="bubble" aria-hidden />
			{label && <span>{label}</span>}
		</label>
	);
}

/**
 * One choice of a few. Per option: `tip` / `tipDesc` show the app tooltip;
 * `disabledReason` makes the option unavailable but still focusable and
 * hoverable, so its tooltip can say why (a natively disabled button shows no tooltip).
 */
export function Segmented<T extends string>({
	value,
	onChange,
	options,
	size,
	ariaLabel,
	disabled,
}: {
	value: T;
	onChange: (value: T) => void;
	options: Array<{ value: T; label: ReactNode; icon?: ReactNode; disabled?: boolean; tip?: string; tipDesc?: string; disabledReason?: string }>;
	size?: "sm";
	ariaLabel?: string;
	/** Every option unavailable (for example while sheets are being processed). */
	disabled?: boolean;
}) {
	return (
		<div className={`segmented ${size ?? ""}`} role="group" aria-label={ariaLabel}>
			{options.map((option) => {
				const unavailable = Boolean(option.disabledReason) && !disabled;
				return (
					<button
						key={option.value}
						type="button"
						aria-pressed={option.value === value}
						disabled={disabled || option.disabled}
						aria-disabled={unavailable || undefined}
						data-tip={option.tip}
						data-tip-desc={unavailable ? option.disabledReason : option.tipDesc}
						onClick={() => {
							if (!unavailable) onChange(option.value);
						}}
					>
						{option.icon}
						{option.label}
						{/* The reason is in the tooltip; screen readers hear it with the option. */}
						{unavailable && <span className="sr-only">: {option.disabledReason}</span>}
					</button>
				);
			})}
		</div>
	);
}

export function NumberStepper({ value, onChange, min = 0, max = 9999, step = 1, ariaLabel, decimals = 0, disabled }: { value: number; onChange: (value: number) => void; min?: number; max?: number; step?: number; ariaLabel?: string; decimals?: number; disabled?: boolean }) {
	const [text, setText] = useState(String(value));
	useEffect(() => setText(String(value)), [value]);
	const clamp = (next: number) => Math.min(max, Math.max(min, Number(next.toFixed(decimals))));
	const commit = (raw: string) => {
		const parsed = raw.trim() === "" ? NaN : Number(raw);
		if (!Number.isFinite(parsed)) {
			setText(String(value));
			return;
		}
		const next = clamp(parsed);
		// Enter commits and the later blur commits again: only a real change counts
		// (a repeated onChange would add a second undo step for one edit).
		if (next !== value) onChange(next);
		// Show the clamped value even when it equals the current one (typing 999
		// at the maximum must not leave 999 on screen).
		setText(String(next));
	};
	return (
		<div className={`number-input ${disabled ? "disabled" : ""}`}>
			<button type="button" aria-label="Decrease" onClick={() => onChange(clamp(value - step))} disabled={disabled || value <= min}>
				<Minus size={12} weight="bold" />
			</button>
			<input
				aria-label={ariaLabel}
				value={text}
				disabled={disabled}
				inputMode="decimal"
				onChange={(event) => setText(event.target.value)}
				onBlur={(event) => commit(event.target.value)}
				onKeyDown={(event) => {
					if (event.key === "Enter") commit((event.target as HTMLInputElement).value);
					// Shift steps ten at a time, as in the designer's number fields.
					if (event.key === "ArrowUp") {
						event.preventDefault();
						onChange(clamp(value + step * (event.shiftKey ? 10 : 1)));
					}
					if (event.key === "ArrowDown") {
						event.preventDefault();
						onChange(clamp(value - step * (event.shiftKey ? 10 : 1)));
					}
				}}
			/>
			<button type="button" aria-label="Increase" onClick={() => onChange(clamp(value + step))} disabled={disabled || value >= max}>
				<Plus size={12} weight="bold" />
			</button>
		</div>
	);
}

export function PathPicker({ value, placeholder, onPick, onClear, buttonLabel = "Browse", disabled, loading }: { value: string | null; placeholder: string; onPick: () => void; onClear?: () => void; buttonLabel?: string; disabled?: boolean; loading?: boolean }) {
	// While a folder window is open every Browse button waits: one window at a time (lib/folderWindow).
	const windowOpen = useFolderWindowOpen();
	return (
		<div className={`path-field ${value ? "filled" : ""}`}>
			<span className={`path-text ${value ? "" : "placeholder"}`} title={value || undefined}>
				{/* bdi keeps the path left-to-right inside the right-aligned ellipsis box without invisible marks in copied text */}
				{value ? <bdi dir="ltr">{value}</bdi> : placeholder}
			</span>
			{value && onClear && (
				<IconButton label="Clear" size="sm" onClick={onClear} disabled={disabled}>
					<X size={14} />
				</IconButton>
			)}
			<Button size="sm" onClick={onPick} disabled={disabled} loading={loading || windowOpen}>
				{buttonLabel}
			</Button>
		</div>
	);
}

// ---------------------------------------------------------------- display

export function Panel({ title, subtitle, actions, children, footer, bodyClass, className = "", flatHeader }: { title?: ReactNode; subtitle?: ReactNode; actions?: ReactNode; children?: ReactNode; footer?: ReactNode; bodyClass?: string; className?: string; flatHeader?: boolean }) {
	return (
		<section className={`panel ${className}`}>
			{(title || actions) && (
				<header className={`panel-header ${flatHeader ? "flat" : ""}`}>
					<div className="panel-title">
						{typeof title === "string" ? <h2>{title}</h2> : title}
						{subtitle && <p>{subtitle}</p>}
					</div>
					{actions && <div className="row">{actions}</div>}
				</header>
			)}
			{children !== undefined && <div className={bodyClass ?? "panel-body"}>{children}</div>}
			{footer && <footer className="panel-footer">{footer}</footer>}
		</section>
	);
}

const STATUS_TEXT: Record<string, string> = { ok: "OK", review: "Needs review", error: "Error" };

export function StatusBadge({ status }: { status: string }) {
	const Icon = status === "ok" ? CheckCircle : status === "error" ? XCircle : WarningCircle;
	return (
		<span className={`badge ${status}`}>
			<Icon size={13} weight="fill" />
			{STATUS_TEXT[status] ?? status}
		</span>
	);
}

export function ProgressBar({ value, max = 100, indeterminate, tone, thin, label }: { value: number; max?: number; indeterminate?: boolean; tone?: "success"; thin?: boolean; label: string }) {
	const percent = max > 0 ? Math.min(100, Math.max(0, (value / max) * 100)) : 0;
	return (
		<div
			className={`progress ${indeterminate ? "indeterminate" : ""} ${tone ?? ""} ${thin ? "thin" : ""}`}
			role="progressbar"
			aria-label={label}
			aria-valuemin={0}
			aria-valuemax={100}
			aria-valuenow={indeterminate ? undefined : Math.round(percent)}
		>
			<div className="bar" style={{ width: `${percent}%` }} />
		</div>
	);
}

export function Stat({ value, label, tone }: { value: ReactNode; label: ReactNode; tone?: "ok" | "review" | "error" | "accent" }) {
	const color = tone === "ok" ? "var(--success)" : tone === "review" ? "var(--warning)" : tone === "error" ? "var(--danger)" : tone === "accent" ? "var(--accent-text)" : undefined;
	return (
		<div className="stat">
			<span className="value" style={color ? { color } : undefined}>
				{value}
			</span>
			<span className="label">{label}</span>
		</div>
	);
}

export function EmptyState({ icon, title, children, actions }: { icon?: ReactNode; title: ReactNode; children?: ReactNode; actions?: ReactNode }) {
	return (
		<div className="empty">
			{icon && <div className="empty-icon">{icon}</div>}
			<h2>{title}</h2>
			{children && <p>{children}</p>}
			{actions && <div className="row wrap" style={{ justifyContent: "center" }}>{actions}</div>}
		</div>
	);
}

export function Notice({ tone = "info", children, title, action }: { tone?: "info" | "warning" | "error" | "success"; children?: ReactNode; title?: ReactNode; action?: ReactNode }) {
	const Icon = tone === "success" ? CheckCircle : tone === "error" ? XCircle : tone === "warning" ? WarningCircle : Info;
	return (
		<div className={`notice ${tone}`} role={tone === "error" ? "alert" : "status"}>
			<Icon size={18} weight="fill" />
			<div className="grow col" style={{ gap: 2 }}>
				{title && <strong>{title}</strong>}
				{children && <div>{children}</div>}
			</div>
			{action}
		</div>
	);
}

export function Spinner({ size = 16 }: { size?: number }) {
	return <span className="spinner" style={{ width: size, height: size }} aria-hidden />;
}

// ----------------------------------------------------------------- dialogs

/** The controls Tab visits inside ``root``: buttons, links, fields, section toggles and [tabindex]. A closed
 * section's fields are left out (Chromium and WebKit still give them a box, but they cannot take focus). */
export function tabTargets(root: HTMLElement): HTMLElement[] {
	return Array.from(root.querySelectorAll<HTMLElement>("button, [href], input, select, textarea, summary, [tabindex]:not([tabindex='-1'])")).filter((item) => {
		if (item.hasAttribute("disabled") || item.tabIndex < 0 || !item.getClientRects().length || getComputedStyle(item).visibility === "hidden") return false;
		const closed = item.closest("details:not([open])");
		return !closed || (item.tagName === "SUMMARY" && item.parentElement === closed);
	});
}

/** Move focus one control on (back with ``backwards``), wrapping. Tab moves through the controls in every browser:
 * Safari's default order skips buttons. A control that does not take focus is skipped, so none can stop Tab. */
export function moveFocus(items: HTMLElement[], backwards: boolean): void {
	const count = items.length;
	const at = items.indexOf(document.activeElement as HTMLElement);
	const start = at >= 0 ? at : backwards ? count : -1;
	for (let step = 1; step <= count; step++) {
		const item = items[(((start + (backwards ? -step : step)) % count) + count) % count];
		item.focus();
		if (document.activeElement === item) return;
	}
}

/** Open dialogs, newest last: only the newest one moves focus on Tab. */
const openDialogs: HTMLElement[] = [];

export function Dialog({ open, onClose, title, description, children, footer, size, dismissable = true }: { open: boolean; onClose: () => void; title: ReactNode; description?: ReactNode; children?: ReactNode; footer?: ReactNode; size?: "wide" | "xwide"; dismissable?: boolean }) {
	const ref = useRef<HTMLDivElement>(null);
	const titleId = useId();
	// Parents often pass a new onClose each render; keep the setup effect (which
	// moves focus into the dialog) from re-running and stealing focus.
	const onCloseRef = useRef(onClose);
	onCloseRef.current = onClose;
	// The element to give focus back to, taken while rendering the opening: by the
	// time effects run, a child's autoFocus has already moved focus into the dialog.
	const returnFocus = useRef<HTMLElement | null>(null);
	const wasOpen = useRef(false);
	if (open && !wasOpen.current) returnFocus.current = document.activeElement as HTMLElement | null;
	wasOpen.current = open;
	useEffect(() => {
		if (!open) return;
		const previous = returnFocus.current;
		const node = ref.current;
		if (node) openDialogs.push(node);
		// A control marked data-autofocus wins; otherwise keep a child's own autoFocus, else the first field or button.
		const marked = node?.querySelector<HTMLElement>("[data-autofocus]");
		if (marked) marked.focus();
		else if (!(node && document.activeElement && node.contains(document.activeElement))) node?.querySelector<HTMLElement>("input, select, textarea, button:not([data-close])")?.focus();
		const onKey = (event: KeyboardEvent) => {
			if (event.key === "Escape" && dismissable) {
				event.stopPropagation();
				onCloseRef.current();
			}
			// Tab stays among the dialog's own controls (moveFocus); a lightbox above it handles Tab first.
			if (event.key === "Tab" && node && !event.defaultPrevented && openDialogs[openDialogs.length - 1] === node) {
				const items = tabTargets(node);
				if (!items.length) return;
				event.preventDefault();
				moveFocus(items, event.shiftKey);
			}
		};
		document.addEventListener("keydown", onKey, true);
		return () => {
			document.removeEventListener("keydown", onKey, true);
			if (node && openDialogs.includes(node)) openDialogs.splice(openDialogs.lastIndexOf(node), 1);
			previous?.focus?.();
		};
	}, [open, dismissable]);
	if (!open) return null;
	return (
		<div className="dialog-backdrop" onMouseDown={(event) => event.target === event.currentTarget && dismissable && onClose()}>
			<div className={`dialog ${size ?? ""}`} role="dialog" aria-modal="true" aria-labelledby={titleId} ref={ref}>
				<div className="dialog-header">
					<div className="col" style={{ gap: 0 }}>
						<h2 id={titleId}>{title}</h2>
						{description && <p>{description}</p>}
					</div>
					{dismissable && (
						<IconButton label="Close" data-close onClick={onClose}>
							<X size={16} />
						</IconButton>
					)}
				</div>
				{children !== undefined && <div className="dialog-body">{children}</div>}
				{footer && <div className="dialog-footer">{footer}</div>}
			</div>
		</div>
	);
}

type ConfirmOptions = { title: string; body?: ReactNode; confirmLabel: string; danger?: boolean; cancelLabel?: string };
const ConfirmContext = createContext<(options: ConfirmOptions) => Promise<boolean>>(async () => false);

export function ConfirmProvider({ children }: { children: ReactNode }) {
	const [state, setState] = useState<(ConfirmOptions & { resolve: (value: boolean) => void }) | null>(null);
	const pending = useRef<((value: boolean) => void) | null>(null);
	const confirm = useCallback(
		(options: ConfirmOptions) =>
			new Promise<boolean>((resolve) => {
				// A question asked while another is open replaces it: the earlier caller gets Cancel
				// instead of waiting for ever (inspection W6).
				pending.current?.(false);
				pending.current = resolve;
				setState({ ...options, resolve });
			}),
		[],
	);
	const close = (value: boolean) => {
		state?.resolve(value);
		if (pending.current === state?.resolve) pending.current = null;
		setState(null);
	};
	return (
		<ConfirmContext.Provider value={confirm}>
			{children}
			<Dialog
				open={Boolean(state)}
				onClose={() => close(false)}
				title={state?.title ?? ""}
				footer={
					<>
						{/* Enter confirms ordinary questions; for destructive ones the safe choice has focus. */}
						<Button onClick={() => close(false)} data-autofocus={state?.danger ? "" : undefined}>
							{state?.cancelLabel ?? "Cancel"}
						</Button>
						<Button variant={state?.danger ? "danger-solid" : "primary"} onClick={() => close(true)} data-autofocus={state?.danger ? undefined : ""}>
							{state?.confirmLabel}
						</Button>
					</>
				}
			>
				{state?.body && <div className="secondary-text">{state.body}</div>}
			</Dialog>
		</ConfirmContext.Provider>
	);
}

export const useConfirm = () => useContext(ConfirmContext);

// ----------------------------------------------------------------- toasts

export function ToastStack() {
	const { toasts, dismissToast } = useApp();
	return (
		<div className="toast-stack" aria-live="polite">
			{toasts.map((toast) => {
				const Icon = toast.kind === "success" ? CheckCircle : toast.kind === "error" ? XCircle : Info;
				return (
					<div key={toast.id} className={`toast ${toast.kind}`} role={toast.kind === "error" ? "alert" : "status"}>
						<Icon className="toast-icon" size={18} weight="fill" />
						<div className="grow">
							<div className="toast-title">{toast.title}</div>
							{toast.body && <div className="toast-body">{toast.body}</div>}
						</div>
						{toast.action && (
							<button
								type="button"
								className="btn sm toast-action"
								onClick={() => {
									toast.action?.onClick();
									dismissToast(toast.id);
								}}
							>
								{toast.action.label}
							</button>
						)}
						<IconButton label="Dismiss" size="sm" onClick={() => dismissToast(toast.id)}>
							<X size={13} />
						</IconButton>
					</div>
				);
			})}
		</div>
	);
}

// ------------------------------------------------------------------- menus

/**
 * Dropdown menu. The list is rendered in a portal with fixed coordinates, so a
 * card, table cell or scrolling panel with overflow hidden never cuts it off.
 * It opens below the trigger (or above when there is no room), aligned to the
 * trigger's right or left edge, and stays inside the window.
 */
export function Menu({ trigger, children, align = "right" }: { trigger: (props: { onClick: () => void; "aria-expanded": boolean }) => ReactNode; children: (close: () => void) => ReactNode; align?: "left" | "right" }) {
	const [open, setOpen] = useState(false);
	const [position, setPosition] = useState<{ left: number; top: number; upward: boolean } | null>(null);
	const ref = useRef<HTMLDivElement>(null);
	const menuRef = useRef<HTMLDivElement>(null);
	/** Close and give focus back to the menu button, so a dialog an item opens returns focus there too. */
	const closeToTrigger = useCallback(() => {
		setOpen(false);
		ref.current?.querySelector<HTMLElement>("button, a[href], [tabindex]")?.focus();
	}, []);
	useLayoutEffect(() => {
		if (!open) {
			setPosition(null);
			return;
		}
		const place = () => {
			const menu = menuRef.current;
			const anchor = ref.current?.getBoundingClientRect();
			if (!menu || !anchor) return;
			const width = menu.offsetWidth;
			const height = menu.offsetHeight;
			const upward = window.innerHeight - anchor.bottom < height + 12 && anchor.top > height + 12;
			const left = Math.min(Math.max(8, align === "right" ? anchor.right - width : anchor.left), window.innerWidth - width - 8);
			const top = Math.min(Math.max(8, upward ? anchor.top - 4 - height : anchor.bottom + 4), window.innerHeight - height - 8);
			setPosition({ left, top, upward });
		};
		place();
		// Follow the trigger when a panel scrolls or the window resizes.
		window.addEventListener("resize", place);
		window.addEventListener("scroll", place, true);
		return () => {
			window.removeEventListener("resize", place);
			window.removeEventListener("scroll", place, true);
		};
	}, [open, align]);
	useEffect(() => {
		if (!open) return;
		const onDown = (event: MouseEvent) => {
			const target = event.target as Node;
			if (ref.current?.contains(target) || menuRef.current?.contains(target)) return;
			setOpen(false);
		};
		const onKey = (event: KeyboardEvent) => {
			if (event.key === "Escape") {
				// Handled: the screen behind (e.g. the guide closing on Esc) must not act on it too.
				event.preventDefault();
				closeToTrigger();
				return;
			}
			// Arrow keys move between the items once focus is inside the menu.
			const menu = menuRef.current;
			if (!menu || (event.key !== "ArrowDown" && event.key !== "ArrowUp")) return;
			const items = Array.from(menu.querySelectorAll<HTMLElement>("button:not(:disabled), a[href]"));
			if (!items.length) return;
			event.preventDefault();
			const index = items.indexOf(document.activeElement as HTMLElement);
			const next = index < 0 ? (event.key === "ArrowDown" ? 0 : items.length - 1) : (index + (event.key === "ArrowDown" ? 1 : -1) + items.length) % items.length;
			items[next].focus();
		};
		document.addEventListener("mousedown", onDown);
		document.addEventListener("keydown", onKey);
		return () => {
			document.removeEventListener("mousedown", onDown);
			document.removeEventListener("keydown", onKey);
		};
	}, [open, closeToTrigger]);
	return (
		<div ref={ref} style={{ position: "relative", display: "inline-flex" }}>
			{trigger({ onClick: () => setOpen((value) => !value), "aria-expanded": open })}
			{open &&
				createPortal(
					<div
						ref={menuRef}
						className="menu"
						role="menu"
						style={{
							position: "fixed",
							left: position?.left ?? -9999,
							top: position?.top ?? -9999,
							visibility: position ? "visible" : "hidden",
							transformOrigin: `${position?.upward ? "bottom" : "top"} ${align === "right" ? "right" : "left"}`,
						}}
					>
						{children(closeToTrigger)}
					</div>,
					document.body,
				)}
		</div>
	);
}

/**
 * "Use defaults": puts the values of one form or panel back to their defaults.
 * Disabled (with a tooltip saying so) when nothing differs from the defaults.
 */
export function DefaultsButton({ onClick, isDefault, disabled, disabledReason, label = "Use defaults", what }: { onClick: () => void; isDefault?: boolean; disabled?: boolean; disabledReason?: string; label?: string; what?: string }) {
	const off = Boolean(isDefault || disabled);
	return (
		<button
			type="button"
			className="defaults-btn"
			onClick={onClick}
			disabled={off}
			data-tip={disabled ? (disabledReason ?? "Not available right now") : isDefault ? "Already using the defaults" : label}
			data-tip-desc={off ? undefined : `Puts ${what ?? "these settings"} back to their default values.`}
		>
			<ArrowCounterClockwise size={13} weight="bold" />
			<span>{label}</span>
		</button>
	);
}

/** Measure an element's content box (for canvases that fit their container). */
export function useElementSize<T extends HTMLElement>(): [React.RefObject<T>, { width: number; height: number }] {
	const ref = useRef<T>(null);
	const [size, setSize] = useState({ width: 0, height: 0 });
	useLayoutEffect(() => {
		const node = ref.current;
		if (!node) return;
		const observer = new ResizeObserver((entries) => {
			const rect = entries[0].contentRect;
			setSize({ width: Math.round(rect.width), height: Math.round(rect.height) });
		});
		observer.observe(node);
		return () => observer.disconnect();
	}, []);
	return [ref, size];
}
