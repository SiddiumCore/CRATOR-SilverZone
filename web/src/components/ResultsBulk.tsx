import { FormEvent, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { ArrowCounterClockwise, CheckCircle, CircleDashed, Copy, DotsThree, FileArrowDown, PencilSimple, X } from "@phosphor-icons/react";
import type { RunSummary } from "../api/platform";
import { columnOptions, lettersOnly, normalizeEntry, optionHint, toggleOption } from "../lib/fieldOptions";
import { formatNumber } from "../lib/store";
import { Button, Dialog, Field, IconButton, Menu } from "../ui";
import { parseMarked } from "./SheetViewer";

/**
 * Pieces of the Results screen for acting on several sheets at once: the
 * row checkbox, the bar shown while sheets are selected, and the "Set value"
 * dialog. The screen owns the selection and the requests.
 */

export function plural(count: number, word: string, many = `${word}s`): string {
	return `${formatNumber(count)} ${count === 1 ? word : many}`;
}

/**
 * A row or header checkbox. Clicks are handled by its table cell (which also
 * reads Shift for range selection), so the box itself is not a tab stop.
 */
export function SelectBox({ checked, indeterminate = false, label }: { checked: boolean; indeterminate?: boolean; label: string }) {
	const ref = useRef<HTMLInputElement>(null);
	useLayoutEffect(() => {
		if (ref.current) ref.current.indeterminate = indeterminate && !checked;
	}, [indeterminate, checked]);
	return <input ref={ref} type="checkbox" className="select-box" checked={checked} readOnly tabIndex={-1} aria-label={label} />;
}

export type BulkBusy = "verify" | "unverify" | "set" | "revert" | "export" | "copy" | null;

/**
 * Shown in place of the review top bar while sheets are ticked: same height,
 * so nothing below moves; the filters and search stay usable.
 */
export function BulkBar({
	count,
	allMatching,
	canSelectAllMatching,
	total,
	filterLabel,
	busy,
	onSelectAllMatching,
	onClear,
	onVerify,
	onUnverify,
	onSetValue,
	onRevert,
	onExport,
	onCopy,
}: {
	count: number;
	allMatching: boolean;
	canSelectAllMatching: boolean;
	total: number;
	/** The filter and search the ticks come from (null: all sheets). */
	filterLabel: string | null;
	busy: BulkBusy;
	onSelectAllMatching: () => void;
	onClear: () => void;
	onVerify: () => void;
	onUnverify: () => void;
	onSetValue: () => void;
	onRevert: () => void;
	onExport: () => void;
	onCopy: () => void;
}) {
	const working = busy !== null;
	return (
		<div className="bulk-bar" role="region" aria-label="Selected sheets">
			<div className="bulk-bar-summary">
				<IconButton label="Clear selection" data-tip-key="Esc" onClick={onClear}>
					<X size={16} />
				</IconButton>
				<strong className="bulk-count" aria-live="polite">
					{allMatching ? `All ${formatNumber(count)} selected` : `${formatNumber(count)} selected`}
				</strong>
				{filterLabel && <span className="bulk-scope truncate">in {filterLabel}</span>}
				{canSelectAllMatching && (
					<button
						type="button"
						className="bulk-link"
						onClick={onSelectAllMatching}
						data-tip={`Select all ${formatNumber(total)} matching sheets`}
						data-tip-desc="Includes the sheets further down the list that are not loaded. The action then applies to every sheet that matches this filter and search."
					>
						Select all {formatNumber(total)}
						<span className="bulk-link-more"> matching</span>
					</button>
				)}
			</div>
			<div className="bulk-bar-actions">
				<Button size="sm" icon={<CheckCircle size={14} />} onClick={onVerify} loading={busy === "verify"} disabled={working} data-tip="Mark verified" data-tip-desc="Marks the selected sheets as checked by a reviewer; their remaining flags are cleared. You can undo it right after.">
					<span className="bulk-label">Mark verified</span>
				</Button>
				<Button size="sm" icon={<CircleDashed size={14} />} onClick={onUnverify} loading={busy === "unverify"} disabled={working} data-tip="Mark not verified" data-tip-desc="Removes the reviewer's verified mark; any flags the sheets had come back.">
					<span className="bulk-label">Mark not verified</span>
				</Button>
				<Button size="sm" icon={<PencilSimple size={14} />} onClick={onSetValue} loading={busy === "set"} disabled={working} data-tip="Set a value" data-tip-desc="Writes one value into a column on every selected sheet, for example the Paper Type.">
					<span className="bulk-label">Set value…</span>
				</Button>
				<Button size="sm" icon={<FileArrowDown size={14} />} onClick={onExport} loading={busy === "export"} disabled={working} data-tip="Export selected" data-tip-desc="Saves a CSV and an Excel file with only these sheets in the results folder. The full result files are not changed.">
					<span className="bulk-label">Export selected</span>
				</Button>
				<Menu
					trigger={(props) => (
						<IconButton label="More actions" disabled={working} {...props}>
							<DotsThree size={18} weight="bold" />
						</IconButton>
					)}
				>
					{(close) => (
						<>
							<button type="button" onClick={() => (close(), onCopy())}>
								<Copy size={15} /> Copy file names
							</button>
							<button type="button" className="danger" onClick={() => (close(), onRevert())}>
								<ArrowCounterClockwise size={15} /> Revert corrections…
							</button>
							<hr />
							<button type="button" onClick={() => (close(), onClear())}>
								<X size={15} /> Clear selection
							</button>
						</>
					)}
				</Menu>
			</div>
		</div>
	);
}

/** Pick a column and a value, validated exactly like typing it into the field editor. */
export function SetValueDialog({
	open,
	onClose,
	summary,
	count,
	initialColumn,
	onApply,
}: {
	open: boolean;
	onClose: () => void;
	summary: RunSummary;
	count: number;
	initialColumn: string | null;
	onApply: (column: string, value: string) => Promise<boolean>;
}) {
	const columns = summary.summary.columns;
	const questionSet = useMemo(() => new Set(summary.questions.map((question) => question.column)), [summary.questions]);
	const details = columns.filter((column) => !questionSet.has(column));
	const questions = columns.filter((column) => questionSet.has(column));
	const [column, setColumn] = useState(columns[0] ?? "");
	const [draft, setDraft] = useState("");
	const [error, setError] = useState<string | null>(null);
	const [busy, setBusy] = useState(false);

	useEffect(() => {
		if (!open) return;
		setColumn(initialColumn && columns.includes(initialColumn) ? initialColumn : details[0] ?? columns[0] ?? "");
		setDraft("");
		setError(null);
		setBusy(false);
	}, [open]); // eslint-disable-line react-hooks/exhaustive-deps

	const options = useMemo(() => (column ? columnOptions(summary.overlay, column) : null), [summary.overlay, column]);
	const upper = useMemo(() => (column ? lettersOnly(summary.overlay, column) : false), [summary.overlay, column]);
	const preview = normalizeEntry(draft, options, upper);
	const chosen = options ? parseMarked(preview ?? "", options.values) : new Set<string>();

	const submit = async (event?: FormEvent) => {
		event?.preventDefault();
		if (busy || !column) return;
		const value = normalizeEntry(draft, options, upper);
		if (value === null) {
			setError(options ? optionHint(options) : "This value cannot be used.");
			return;
		}
		setBusy(true);
		const ok = await onApply(column, value);
		setBusy(false);
		if (ok) onClose();
	};

	const target = plural(count, "selected sheet");
	return (
		<Dialog
			open={open}
			onClose={onClose}
			title="Set a value"
			description={`Writes the same value on ${target}. Sheets that already have it are left as they are.`}
			footer={
				<>
					<Button onClick={onClose}>Cancel</Button>
					<Button variant="primary" onClick={() => void submit()} loading={busy} disabled={!column}>
						Set on {plural(count, "sheet")}
					</Button>
				</>
			}
		>
			<form className="col gap-3" onSubmit={submit}>
				<Field label="Column" htmlFor="bulk-set-column">
					<select id="bulk-set-column" className="select" value={column} onChange={(event) => (setColumn(event.target.value), setError(null))}>
						{details.length > 0 && (
							<optgroup label="Sheet details">
								{details.map((name) => (
									<option key={name} value={name}>
										{name}
									</option>
								))}
							</optgroup>
						)}
						{questions.length > 0 && (
							<optgroup label="Questions">
								{questions.map((name) => (
									<option key={name} value={name}>
										{name}
									</option>
								))}
							</optgroup>
						)}
					</select>
				</Field>
				<Field label="Value" htmlFor="bulk-set-value" error={error} help={options ? optionHint(options) : "Leave it blank to clear the value."}>
					{options && (
						<div className="option-bubbles" role="group" aria-label={`Answer for ${column}`}>
							{options.values.map((option) => {
								const isOn = chosen.has(option);
								return (
									<button key={option} type="button" className={`option-bubble ${isOn ? "on" : ""}`} aria-pressed={isOn} onClick={() => (setDraft(toggleOption(option, options, chosen)), setError(null))}>
										{option}
									</button>
								);
							})}
						</div>
					)}
					<input
						id="bulk-set-value"
						className="input mono"
						value={draft}
						placeholder="blank"
						autoComplete="off"
						spellCheck={false}
						aria-invalid={error ? true : undefined}
						onChange={(event) => (setDraft(event.target.value), setError(null))}
					/>
				</Field>
				<p className="small muted">
					{preview === null
						? "Fix the value to continue."
						: preview
							? `${column} becomes “${preview}” on ${target}. You can undo this right after.`
							: `${column} is cleared on ${target}. You can undo this right after.`}
				</p>
			</form>
		</Dialog>
	);
}

/** Copy text to the clipboard (falls back to a hidden text area where the Clipboard API is unavailable). */
export async function copyText(text: string): Promise<void> {
	try {
		if (navigator.clipboard?.writeText) {
			await navigator.clipboard.writeText(text);
			return;
		}
	} catch {
		/* blocked (no focus, permissions): use the fallback below */
	}
	const area = document.createElement("textarea");
	area.value = text;
	area.setAttribute("readonly", "");
	area.style.position = "fixed";
	area.style.opacity = "0";
	document.body.appendChild(area);
	area.select();
	const ok = document.execCommand("copy");
	area.remove();
	if (!ok) throw new Error("The clipboard is not available in this browser.");
}
