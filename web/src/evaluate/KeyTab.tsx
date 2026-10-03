import { memo, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { DotsThree, DownloadSimple, FileArrowUp, Keyboard, MagnifyingGlass, PencilSimple, Plus, Scan, Trash } from "@phosphor-icons/react";
import { importKey, keyFromSheet, keyTemplateUrl, type AnswerValue, type EvalConfig, type EvalContext, type Override, type QuestionMeta } from "../api/evaluate";
import { errorMessage } from "../api/http";
import { runSheets, type SheetRow } from "../api/platform";
import { useApp } from "../lib/store";
import { Button, DefaultsButton, Dialog, Field, IconButton, Menu, Notice, Panel, ProgressBar, useConfirm } from "../ui";
import { evalDefaults, useRestoreEvalDefaults } from "./defaults";
import {
	answeredCount,
	hasMarks,
	isNumeric,
	parseQuickEntry,
	questionLabel,
	rangeText,
	readNumericAnswer,
	readOptionAnswer,
	setNames,
	writeNumericAnswer,
	writeOptionAnswer,
	type OptionAnswer,
} from "./model";

type Update = (fn: (config: EvalConfig) => EvalConfig) => void;

export function KeyTab({ context, config, update, activeSet, setActiveSet }: { context: EvalContext; config: EvalConfig; update: Update; activeSet: string; setActiveSet: (name: string) => void }) {
	const { toast } = useApp();
	const confirm = useConfirm();
	const [typing, setTyping] = useState(false);
	const [masterOpen, setMasterOpen] = useState(false);
	const [importing, setImporting] = useState(false);
	const [renaming, setRenaming] = useState<string | null>(null);
	const fileRef = useRef<HTMLInputElement>(null);
	const gridRef = useRef<HTMLDivElement>(null);
	const questions = useMemo(() => {
		const byColumn = new Map(context.questions.map((question) => [question.column, question]));
		return config.questions.map((column) => byColumn.get(column) ?? { column, field: "", kind: "mcq", options: [], multi: false });
	}, [config.questions, context.questions]);
	const names = setNames(config);
	const answers = config.sets[activeSet]?.answers ?? {};
	const done = answeredCount(config, activeSet);

	const setAnswer = useCallback(
		(column: string, value: AnswerValue | undefined) =>
			update((current) => {
				const set = current.sets[activeSet] ?? { answers: {}, map: {} };
				const nextAnswers = { ...set.answers };
				if (value === undefined) delete nextAnswers[column];
				else nextAnswers[column] = value;
				return { ...current, sets: { ...current.sets, [activeSet]: { ...set, answers: nextAnswers } } };
			}),
		[activeSet, update],
	);
	const setOverride = useCallback(
		(column: string, patch: Override | null) =>
			update((current) => {
				const overrides = { ...current.overrides };
				if (!patch) delete overrides[column];
				else {
					const merged = { ...(overrides[column] ?? {}), ...patch };
					const empty = !merged.marks && !merged.bonus && !merged.drop && (merged.weight ?? 1) === 1;
					if (empty) delete overrides[column];
					else overrides[column] = merged;
				}
				return { ...current, overrides };
			}),
		[update],
	);

	const applyAnswers = (incoming: Record<string, AnswerValue>, target = activeSet, replace = false) =>
		update((current) => {
			const set = current.sets[target] ?? { answers: {}, map: {} };
			return { ...current, sets: { ...current.sets, [target]: { ...set, answers: replace ? { ...incoming } : { ...set.answers, ...incoming } } } };
		});

	const focusQuestion = (index: number) => {
		const node = gridRef.current?.querySelector<HTMLElement>(`[data-q-index="${index}"]`);
		node?.focus();
		node?.scrollIntoView({ block: "nearest" });
	};

	const onImport = async (file: File) => {
		setImporting(true);
		try {
			const imported = await importKey(context.dir, file);
			const importedSets = Object.entries(imported.sets);
			update((current) => {
				let sets = { ...current.sets };
				if (importedSets.length === 1) {
					const [, set] = importedSets[0];
					sets[activeSet] = { ...(sets[activeSet] ?? { map: {} }), answers: { ...set.answers }, map: sets[activeSet]?.map ?? {} };
				} else {
					for (const [name, set] of importedSets) sets = { ...sets, [name]: { answers: { ...set.answers }, map: sets[name]?.map ?? {} } };
				}
				return {
					...current,
					sets,
					marks: imported.marks ?? current.marks,
					sections: imported.sections.length ? imported.sections : current.sections,
					overrides: { ...current.overrides, ...imported.overrides },
				};
			});
			toast("success", `Imported ${imported.count} answers`, imported.warnings.slice(0, 3).join(" ") || `From ${file.name}`);
		} catch (error) {
			toast("error", "The answer key could not be imported", errorMessage(error));
		} finally {
			setImporting(false);
			if (fileRef.current) fileRef.current.value = "";
		}
	};

	const addSet = () => {
		const used = new Set(names);
		// The next set the sheet offers (AA, BB … for a paper type marked once per column), then the next free letter.
		const offered = context.setFields.find((field) => field.column === config.setColumn)?.values ?? [];
		const next = [...offered, ..."ABCDEFGHIJKLMNOPQRSTUVWXYZ".split("")].find((name) => !used.has(name)) ?? `Set ${names.length + 1}`;
		update((current) => ({ ...current, sets: { ...current.sets, [next]: { answers: {}, map: {} } } }));
		setActiveSet(next);
	};
	const removeSet = async (name: string) => {
		if (names.length < 2) return;
		const ok = await confirm({ title: `Delete set ${name}?`, body: "Its answer key is removed. Sheets marked with this set will be reported as an unknown set.", confirmLabel: "Delete set", danger: true });
		if (!ok) return;
		update((current) => {
			const sets = { ...current.sets };
			delete sets[name];
			return { ...current, sets, defaultSet: current.defaultSet === name ? null : current.defaultSet };
		});
		setActiveSet(names.find((item) => item !== name) ?? "A");
	};
	const renameSet = (from: string, raw: string) => {
		const to = raw.trim().slice(0, 40);
		if (!to || to === from) return true;
		if (names.some((name) => name !== from && name.toLowerCase() === to.toLowerCase())) {
			toast("error", `There is already a set called ${to}`);
			return false;
		}
		update((current) => {
			const sets: EvalConfig["sets"] = {};
			for (const [name, body] of Object.entries(current.sets)) sets[name === from ? to : name] = body;
			return { ...current, sets, defaultSet: current.defaultSet === from ? to : current.defaultSet };
		});
		setActiveSet(to);
		return true;
	};
	const copySet = (from: string) => {
		update((current) => ({ ...current, sets: { ...current.sets, [activeSet]: { answers: { ...(current.sets[from]?.answers ?? {}) }, map: current.sets[activeSet]?.map ?? {} } } }));
		toast("info", `Copied set ${from} into set ${activeSet}`);
	};
	const clearSet = async () => {
		const ok = await confirm({ title: `Clear the key for set ${activeSet}?`, body: "All answers in this set are removed.", confirmLabel: "Clear answers", danger: true });
		if (ok) applyAnswers({}, activeSet, true);
	};

	const groups = useMemo(() => {
		const out: Array<{ title: string; items: Array<{ question: QuestionMeta; index: number }> }> = [];
		if (config.sections.length) {
			const placed = new Set<string>();
			for (const section of config.sections) {
				const items = questions.map((question, index) => ({ question, index })).filter(({ question }) => section.questions.includes(question.column));
				items.forEach(({ question }) => placed.add(question.column));
				if (items.length) out.push({ title: section.name, items });
			}
			const rest = questions.map((question, index) => ({ question, index })).filter(({ question }) => !placed.has(question.column));
			if (rest.length) out.push({ title: "Not in a section", items: rest });
			return out;
		}
		let current: (typeof out)[number] | null = null;
		let field = "\u0000";
		questions.forEach((question, index) => {
			if (!current || question.field !== field || current.items.length >= 50) {
				current = { title: "", items: [] };
				out.push(current);
				field = question.field;
			}
			current.items.push({ question, index });
		});
		for (const group of out) group.title = `Questions ${rangeText(group.items.map((item) => item.question.column), config.questions)}`;
		return out;
	}, [config.questions, config.sections, questions]);

	const distribution = useMemo(() => {
		const counts = new Map<string, number>();
		let total = 0;
		for (const question of questions) {
			if (isNumeric(question) || question.kind === "matrix") continue;
			const value = answers[question.column];
			const parsed = readOptionAnswer(value, question.options);
			if (!parsed || parsed === "bonus" || parsed.options.length !== 1) continue;
			counts.set(parsed.options[0], (counts.get(parsed.options[0]) ?? 0) + 1);
			total += 1;
		}
		return { counts: [...counts.entries()].sort((a, b) => a[0].localeCompare(b[0])), total };
	}, [answers, questions]);
	const missing = questions.filter((question) => answers[question.column] === undefined);
	const defaults = evalDefaults(context);
	const restore = useRestoreEvalDefaults(config, update);

	return (
		<div className="eval-key">
			<div className="eval-key-main">
				<Panel
					title="Answer key"
					subtitle="Click the correct option, or select a question and type its letter. Shift-click (or Shift+letter) marks more than one correct option."
					actions={
						<>
							<input ref={fileRef} type="file" accept=".xlsx,.xlsm,.csv,.txt,.tsv" hidden onChange={(event) => event.target.files?.[0] && onImport(event.target.files[0])} />
							<Button size="sm" icon={<Keyboard size={15} />} onClick={() => setTyping(true)}>
								Type answers
							</Button>
							<Menu
								trigger={(props) => (
									<Button size="sm" icon={<FileArrowUp size={15} />} loading={importing} {...props}>
										Import
									</Button>
								)}
							>
								{(close) => (
									<>
										<button type="button" onClick={() => (close(), fileRef.current?.click())}>
											<FileArrowUp size={15} /> From Excel or CSV…
										</button>
										<button type="button" onClick={() => (close(), setMasterOpen(true))}>
											<Scan size={15} /> From a scanned master sheet…
										</button>
										<a role="menuitem" href={keyTemplateUrl(context.dir, names)} download onClick={close}>
											<DownloadSimple size={15} /> Download Excel template
										</a>
									</>
								)}
							</Menu>
						</>
					}
				>
					<div className="col gap-4">
						<div className="set-bar">
							<div className="row wrap" role="tablist" aria-label="Answer key sets">
								{names.map((name) => {
									const count = answeredCount(config, name);
									return (
										<div key={name} className="set-chip-wrap">
											<button type="button" role="tab" aria-selected={name === activeSet} className="chip set-chip" aria-pressed={name === activeSet} onClick={() => setActiveSet(name)}>
												{names.length > 1 || config.setColumn ? `Set ${name}` : "Key"}
												<span className="count">
													{count}/{config.questions.length}
												</span>
											</button>
										</div>
									);
								})}
								<Button size="sm" variant="ghost" icon={<Plus size={14} />} onClick={addSet}>
									Add set
								</Button>
							</div>
							<Menu
								trigger={(props) => (
									<IconButton label="Set options" size="sm" {...props}>
										<DotsThree size={18} weight="bold" />
									</IconButton>
								)}
							>
								{(close) => (
									<>
										{names
											.filter((name) => name !== activeSet)
											.map((name) => (
												<button key={name} type="button" onClick={() => (close(), copySet(name))}>
													Copy answers from set {name}
												</button>
											))}
										<button type="button" onClick={() => (close(), setRenaming(activeSet))}>
											<PencilSimple size={15} /> Rename set {activeSet}…
										</button>
										<button type="button" onClick={() => (close(), clearSet())}>
											<Trash size={15} /> Clear this set
										</button>
										{names.length > 1 && (
											<button type="button" className="danger" onClick={() => (close(), removeSet(activeSet))}>
												<Trash size={15} /> Delete set {activeSet}
											</button>
										)}
									</>
								)}
							</Menu>
						</div>
						<div className="key-grid-wrap" ref={gridRef}>
							{groups.map((group) => (
								<section key={group.title} className="key-group">
									<h3 className="key-group-title">
										{group.title}
										<span className="muted small num">{group.items.filter(({ question }) => answers[question.column] !== undefined).length}/{group.items.length}</span>
									</h3>
									<div className="key-grid">
										{group.items.map(({ question, index }) => (
											<KeyCell
												key={question.column}
												index={index}
												question={question}
												value={answers[question.column]}
												override={config.overrides[question.column]}
												onChange={setAnswer}
												onOverride={setOverride}
												onMove={focusQuestion}
											/>
										))}
									</div>
								</section>
							))}
						</div>
					</div>
				</Panel>
			</div>
			<aside className="eval-key-side">
				<Panel title="Progress" flatHeader>
					<div className="col gap-3">
						<div className="row between">
							<span className="eval-big num">
								{done}
								<span className="muted"> / {config.questions.length}</span>
							</span>
							<span className="small muted">{names.length > 1 || config.setColumn ? `set ${activeSet}` : "keyed"}</span>
						</div>
						<ProgressBar value={done} max={Math.max(1, config.questions.length)} tone={done === config.questions.length ? "success" : undefined} label="Key progress" />
						{missing.length > 0 && (
							<p className="small muted">
								Missing:{" "}
								{missing.slice(0, 8).map((question, index) => (
									<span key={question.column}>
										{index > 0 && ", "}
										<button type="button" className="link-button" onClick={() => focusQuestion(questions.indexOf(question))}>
											{questionLabel(question.column)}
										</button>
									</span>
								))}
								{missing.length > 8 && ` and ${missing.length - 8} more`}. Unkeyed questions are not scored.
							</p>
						)}
						{distribution.total >= 8 && (
							<div className="col gap-2">
								<span className="xsmall muted strong">ANSWER SPREAD</span>
								<div className="key-spread">
									{distribution.counts.map(([option, count]) => (
										<div key={option} className="key-spread-col" title={`${option}: ${count} questions`}>
											<span className="key-spread-bar" style={{ height: `${Math.max(6, (count / Math.max(...distribution.counts.map(([, value]) => value))) * 78)}%` }} />
											<span className="xsmall num">{option}</span>
										</div>
									))}
								</div>
								{distribution.counts.some(([, count]) => count / distribution.total > 0.45) && <p className="xsmall muted">One option is used for most answers. Double-check the key.</p>}
							</div>
						)}
					</div>
				</Panel>
				<Panel
					title="Sets"
					flatHeader
					actions={
						<DefaultsButton
							onClick={() => restore([["setColumn", defaults.setColumn], ["defaultSet", defaults.defaultSet]])}
							isDefault={config.setColumn === defaults.setColumn && config.defaultSet === defaults.defaultSet}
							what="the set options"
						/>
					}
				>
					<SetColumnSettings context={context} config={config} update={update} />
				</Panel>
			</aside>
			<QuickEntryDialog open={typing} onClose={() => setTyping(false)} questions={questions} onApply={(incoming, count) => (applyAnswers(incoming), toast("success", `Filled ${count} answers in ${names.length > 1 ? `set ${activeSet}` : "the key"}`))} />
			{renaming && <RenameSetDialog name={renaming} onClose={() => setRenaming(null)} onRename={(next) => renameSet(renaming, next)} />}
			<MasterSheetDialog open={masterOpen} onClose={() => setMasterOpen(false)} dir={context.dir} onApply={(incoming, message) => (applyAnswers(incoming, activeSet, true), toast("success", message))} />
		</div>
	);
}

// ------------------------------------------------------------------- cells

const KeyCell = memo(function KeyCell({
	index,
	question,
	value,
	override,
	onChange,
	onOverride,
	onMove,
}: {
	index: number;
	question: QuestionMeta;
	value: AnswerValue | undefined;
	override: Override | undefined;
	onChange: (column: string, value: AnswerValue | undefined) => void;
	onOverride: (column: string, patch: Override | null) => void;
	onMove: (index: number) => void;
}) {
	const numeric = isNumeric(question);
	const parsed = numeric ? null : readOptionAnswer(value, question.options);
	const bonusKey = parsed === "bonus";
	const answer: OptionAnswer | null = parsed && parsed !== "bonus" ? parsed : null;
	const toggle = (option: string, additive: boolean) => {
		const current = answer?.options ?? [];
		let next: string[];
		if (additive) next = current.includes(option) ? current.filter((item) => item !== option) : [...current, option];
		else next = current.length === 1 && current[0] === option ? [] : [option];
		onChange(question.column, writeOptionAnswer({ mode: answer?.mode ?? "all", options: next }, question.options));
	};
	const onKeyDown = (event: React.KeyboardEvent<HTMLDivElement>) => {
		if ((event.target as HTMLElement).tagName === "INPUT") return;
		const key = event.key;
		if (key === "ArrowRight" || key === "ArrowDown" || key === "Enter") {
			event.preventDefault();
			onMove(index + 1);
			return;
		}
		if (key === "ArrowLeft" || key === "ArrowUp") {
			event.preventDefault();
			onMove(Math.max(0, index - 1));
			return;
		}
		if (key === "Backspace" || key === "Delete") {
			event.preventDefault();
			onChange(question.column, undefined);
			if (key === "Backspace") onMove(Math.max(0, index - 1));
			return;
		}
		if (key === "*") {
			event.preventDefault();
			onChange(question.column, "*");
			onMove(index + 1);
			return;
		}
		if (numeric || event.ctrlKey || event.metaKey || event.altKey) return;
		const upper = key.toUpperCase();
		const byLetter = question.options.find((option) => option.toUpperCase() === upper);
		// event.code keeps Shift+digit working ("!" is Shift+1 on most layouts).
		const digit = /^Digit([1-9])$/.exec(event.code)?.[1] ?? (/^[1-9]$/.test(key) ? key : undefined);
		const byDigit = digit && !question.options.includes(digit) ? question.options[Number(digit) - 1] : undefined;
		const option = byLetter ?? byDigit;
		if (!option) return;
		event.preventDefault();
		if (event.shiftKey) {
			toggle(option, true);
			return;
		}
		// Typing the key again keeps it (re-checking a key by retyping must not clear it).
		onChange(question.column, writeOptionAnswer({ mode: answer?.mode ?? "all", options: [option] }, question.options));
		onMove(index + 1);
	};
	const badges: string[] = [];
	if (override?.drop) badges.push("Dropped");
	if (override?.bonus) badges.push(override.bonus === "all" ? "Bonus" : "Bonus if tried");
	if (override?.weight && override.weight !== 1) badges.push(`×${override.weight}`);
	if (hasMarks(override?.marks)) badges.push("Custom marks");
	const keyed = value !== undefined;
	return (
		<div className={`key-cell ${keyed ? "keyed" : ""} ${override?.drop ? "dropped" : ""}`} tabIndex={0} data-q-index={index} onKeyDown={onKeyDown} aria-label={`Question ${questionLabel(question.column)}`}>
			<span className="key-num num">{questionLabel(question.column)}</span>
			{numeric ? (
				<NumericKey value={value} onChange={(next) => onChange(question.column, next)} />
			) : bonusKey ? (
				<span className="badge accent">Any answer is correct</span>
			) : (
				<span className="key-options">
					{question.options.map((option) => {
						const on = Boolean(answer?.options.includes(option));
						return (
							<button
								key={option}
								type="button"
								tabIndex={-1}
								className={`key-bubble ${on ? "on" : ""} ${on && answer?.mode === "any" ? "any" : ""} ${option.length > 1 ? "wide" : ""}`}
								aria-pressed={on}
								aria-label={`Option ${option}`}
								onClick={(event) => toggle(option, event.shiftKey || event.ctrlKey || event.metaKey)}
							>
								{option}
							</button>
						);
					})}
				</span>
			)}
			{badges.length > 0 && <span className="key-badges xsmall">{badges.join(" · ")}</span>}
			<Menu
				trigger={(props) => (
					<button type="button" tabIndex={-1} className="key-more" aria-label={`Options for question ${questionLabel(question.column)}`} {...props}>
						<DotsThree size={16} weight="bold" />
					</button>
				)}
			>
				{(close) => (
					<>
						{answer && answer.options.length > 1 && (
							<button type="button" onClick={() => (close(), onChange(question.column, writeOptionAnswer({ mode: answer.mode === "any" ? "all" : "any", options: answer.options }, question.options)))}>
								{answer.mode === "any" ? "Require all marked options" : "Accept any one of the marked options"}
							</button>
						)}
						<button type="button" onClick={() => (close(), onChange(question.column, bonusKey ? undefined : "*"))}>
							{bonusKey ? "Remove 'any answer is correct'" : "Any answer is correct"}
						</button>
						<button type="button" onClick={() => (close(), onOverride(question.column, { bonus: override?.bonus === "all" ? null : "all" }))}>
							{override?.bonus === "all" ? "Remove bonus" : "Bonus: full marks for everyone"}
						</button>
						<button type="button" onClick={() => (close(), onOverride(question.column, { bonus: override?.bonus === "attempted" ? null : "attempted" }))}>
							{override?.bonus === "attempted" ? "Remove bonus" : "Bonus: full marks if attempted"}
						</button>
						<button type="button" onClick={() => (close(), onOverride(question.column, { drop: !override?.drop }))}>
							{override?.drop ? "Score this question again" : "Drop question (not scored)"}
						</button>
						<button type="button" onClick={() => (close(), onOverride(question.column, { weight: (override?.weight ?? 1) === 2 ? 1 : 2 }))}>
							{(override?.weight ?? 1) === 2 ? "Count once" : "Count double"}
						</button>
						{override && (
							<button type="button" onClick={() => (close(), onOverride(question.column, null))}>
								Clear adjustments
							</button>
						)}
					</>
				)}
			</Menu>
		</div>
	);
});

function NumericKey({ value, onChange }: { value: AnswerValue | undefined; onChange: (value: AnswerValue | undefined) => void }) {
	const initial = readNumericAnswer(value);
	const [text, setText] = useState(initial.value);
	const [tol, setTol] = useState(initial.tol);
	useEffect(() => {
		const next = readNumericAnswer(value);
		setText(next.value);
		setTol(next.tol);
	}, [value]);
	// Save only real edits: focusing and leaving a field must not rewrite (or drop) a complex key.
	const commit = (nextText = text, nextTol = tol) => {
		const before = readNumericAnswer(value);
		if (nextText.trim() === before.value.trim() && nextTol.trim() === before.tol.trim()) return;
		onChange(writeNumericAnswer({ value: nextText, tol: nextTol }));
	};
	return (
		<span className="key-numeric">
			<input className="input sm num" value={text} placeholder="value" aria-label="Correct value" onChange={(event) => setText(event.target.value)} onBlur={() => commit()} onKeyDown={(event) => event.key === "Enter" && commit()} />
			<span className="muted small">±</span>
			<input className="input sm num tol" value={tol} placeholder="0" aria-label="Tolerance" onChange={(event) => setTol(event.target.value)} onBlur={() => commit()} onKeyDown={(event) => event.key === "Enter" && commit()} />
		</span>
	);
}

// --------------------------------------------------------------- side panels

function SetColumnSettings({ context, config, update }: { context: EvalContext; config: EvalConfig; update: Update }) {
	const names = setNames(config);
	const candidates = Array.from(new Set([...context.setFields.map((field) => field.column), ...context.columns.filter((column) => !config.questions.includes(column))]));
	return (
		<div className="col gap-3">
			<Field label="Which field tells the set?" help={config.setColumn ? "Each sheet is scored with the key of the set marked on it." : "Everyone is scored with one key."}>
				<select className="input" value={config.setColumn ?? ""} onChange={(event) => update((current) => ({ ...current, setColumn: event.target.value || null }))}>
					<option value="">Everyone uses the same key</option>
					{candidates.map((column) => (
						<option key={column} value={column}>
							{column}
						</option>
					))}
				</select>
			</Field>
			{config.setColumn && (
				<Field label="If the set is blank or unreadable" help="Otherwise the sheet is reported as an unknown set and scores zero.">
					<select className="input" value={config.defaultSet ?? ""} onChange={(event) => update((current) => ({ ...current, defaultSet: event.target.value || null }))}>
						<option value="">Report it (score 0)</option>
						{names.map((name) => (
							<option key={name} value={name}>
								Use set {name}
							</option>
						))}
					</select>
				</Field>
			)}
			{config.setColumn && context.setFields.find((field) => field.column === config.setColumn)?.values.some((value) => !names.includes(value)) && (
				<Notice tone="warning">
					The sheet offers sets {context.setFields.find((field) => field.column === config.setColumn)!.values.join(", ")}; add a key for each one you use.
				</Notice>
			)}
		</div>
	);
}

function QuickEntryDialog({ open, onClose, questions, onApply }: { open: boolean; onClose: () => void; questions: QuestionMeta[]; onApply: (answers: Record<string, AnswerValue>, count: number) => void }) {
	const [text, setText] = useState("");
	const [start, setStart] = useState(0);
	useEffect(() => {
		if (open) setText("");
	}, [open]);
	const parsed = useMemo(() => parseQuickEntry(text, questions, start), [text, questions, start]);
	const preview = Object.entries(parsed.answers).slice(0, 14);
	return (
		<Dialog
			open={open}
			onClose={onClose}
			title="Type or paste answers"
			description="Paste a run of letters (CABDA…), space-separated answers, or numbered answers like 1-C, 2-A. Use - or X to skip a question."
			footer={
				<>
					<Button onClick={onClose}>Cancel</Button>
					<Button variant="primary" disabled={!parsed.count} onClick={() => (onApply(parsed.answers, parsed.count), onClose())}>
						Fill {parsed.count || ""} answers
					</Button>
				</>
			}
		>
			<div className="col gap-3">
				<textarea className="textarea input mono" rows={5} value={text} autoFocus placeholder="CABDA BDCCA …" onChange={(event) => setText(event.target.value)} />
				<Field label="Start at question">
					<select className="input" value={start} onChange={(event) => setStart(Number(event.target.value))}>
						{questions.map((question, index) => (
							<option key={question.column} value={index}>
								{questionLabel(question.column)}
							</option>
						))}
					</select>
				</Field>
				{parsed.count > 0 && (
					<div className="quick-preview small">
						{preview.map(([column, value]) => (
							<span key={column} className="quick-chip">
								<span className="muted">{questionLabel(column)}</span> {String(value)}
							</span>
						))}
						{parsed.count > preview.length && <span className="muted">+{parsed.count - preview.length} more</span>}
					</div>
				)}
				{parsed.skipped.length > 0 && <Notice tone="warning">Not understood for: {parsed.skipped.slice(0, 10).join(", ")}</Notice>}
			</div>
		</Dialog>
	);
}

function RenameSetDialog({ name, onClose, onRename }: { name: string; onClose: () => void; onRename: (next: string) => boolean }) {
	const [text, setText] = useState(name);
	const submit = () => {
		if (onRename(text)) onClose();
	};
	return (
		<Dialog
			open
			onClose={onClose}
			title={`Rename set ${name}`}
			description="Use exactly what students mark on the sheet for this set (for example A, 2 or P)."
			footer={
				<>
					<Button onClick={onClose}>Cancel</Button>
					<Button variant="primary" onClick={submit} disabled={!text.trim()}>
						Rename
					</Button>
				</>
			}
		>
			<Field label="Set name">
				<input className="input" value={text} autoFocus maxLength={40} onChange={(event) => setText(event.target.value)} onKeyDown={(event) => event.key === "Enter" && submit()} />
			</Field>
		</Dialog>
	);
}

function MasterSheetDialog({ open, onClose, dir, onApply }: { open: boolean; onClose: () => void; dir: string; onApply: (answers: Record<string, AnswerValue>, message: string) => void }) {
	const { toast } = useApp();
	const [query, setQuery] = useState("");
	const [rows, setRows] = useState<SheetRow[]>([]);
	const [busy, setBusy] = useState<string | null>(null);
	useEffect(() => {
		if (!open) return;
		const timer = window.setTimeout(() => {
			runSheets(dir, { q: query, limit: 40 })
				.then((response) => setRows(response.sheets))
				.catch(() => setRows([]));
		}, 160);
		return () => window.clearTimeout(timer);
	}, [dir, open, query]);
	const pick = async (file: string) => {
		setBusy(file);
		try {
			const result = await keyFromSheet(dir, file);
			const notes = [result.blank.length ? `${result.blank.length} blank` : "", result.multi.length ? `${result.multi.length} with several marks (kept as multi-correct)` : "", result.invalid.length ? `${result.invalid.length} unreadable` : ""].filter(Boolean).join(", ");
			onApply(result.answers, `Key taken from ${file}${notes ? ` · ${notes}` : ""}`);
			onClose();
		} catch (error) {
			toast("error", "That sheet could not be used", errorMessage(error));
		} finally {
			setBusy(null);
		}
	};
	return (
		<Dialog open={open} onClose={onClose} title="Use a scanned master sheet" description="Fill one sheet with the correct answers, scan it with the batch, and pick it here. Its marks become the key for the selected set.">
			<div className="col gap-3">
				<div className="search-box">
					<MagnifyingGlass size={15} />
					<input className="input" placeholder="Search file name or ID" value={query} autoFocus onChange={(event) => setQuery(event.target.value)} />
				</div>
				<div className="master-list">
					{rows.map((row) => (
						<button key={row.i} type="button" className="master-row" onClick={() => pick(row.file)} disabled={Boolean(busy)}>
							<span className="truncate">{row.file}</span>
							<span className="muted small">{busy === row.file ? "Reading…" : "Use as key"}</span>
						</button>
					))}
					{!rows.length && <p className="small muted">No sheets match.</p>}
				</div>
			</div>
		</Dialog>
	);
}
