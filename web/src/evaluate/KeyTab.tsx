import { memo, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Check, DotsThree, DownloadSimple, FileArrowUp, Keyboard, MagnifyingGlass, PencilSimple, Plus, Scan, Trash, X } from "@phosphor-icons/react";
import { importKey, keyFromSheet, keyTemplateFile, type AnswerValue, type EvalConfig, type EvalContext, type Override, type QuestionMeta } from "../api/evaluate";
import { errorMessage } from "../api/http";
import { runSheets, type SheetRow } from "../api/platform";
import { listError, ListPreparing, ready } from "../api/resultsList";
import { GuideLink } from "../guide/GuideLink";
import { useApp } from "../lib/store";
import { Button, DefaultsButton, Dialog, Field, IconButton, Menu, Notice, Panel, ProgressBar, useConfirm } from "../ui";
import { evalDefaults, useRestoreEvalDefaults } from "./defaults";
import {
	applyScoringMode,
	hasMarks,
	isNumeric,
	needsNoKey,
	onlyAnswerSets,
	parseQuickEntry,
	questionLabel,
	rangeText,
	readNumericAnswer,
	readOptionAnswer,
	SCORING_CHOICES,
	scoringMode,
	setNames,
	settledCount,
	writeNumericAnswer,
	writeOptionAnswer,
	type OptionAnswer,
	type ScoringMode,
} from "./model";

type Update = (fn: (config: EvalConfig) => EvalConfig) => void;

type OverrideField = "marks" | "bonus" | "drop";
/** An imported key file; `stated`: per question, the override fields its row gives a value for. */
type ImportedKey = Awaited<ReturnType<typeof importKey>> & { stated?: Record<string, OverrideField[]> };

/**
 * Lay a key file's adjustments over the config question by question: only the
 * fields the file gives for a question replace the config's, the rest (weight,
 * own marks, bonus or drop it does not mention) are kept. Bonus and drop are
 * one scoring choice, so a file that sets one makes it the question's only
 * choice. An older agent sends no `stated`: then the fields in its overrides count.
 */
function mergeImportedOverrides(config: EvalConfig, imported: ImportedKey): EvalConfig {
	const fields: OverrideField[] = ["marks", "bonus", "drop"];
	const stated = imported.stated ?? Object.fromEntries(Object.entries(imported.overrides).map(([column, override]) => [column, fields.filter((field) => override[field] !== undefined)]));
	let next = config;
	for (const [column, given] of Object.entries(stated)) {
		const file = imported.overrides[column] ?? {};
		const overrides = { ...next.overrides };
		const override: Override = { ...(overrides[column] ?? {}) };
		if (given.includes("marks")) override.marks = file.marks ?? null; // the same as its section's: no own marks
		if (given.includes("bonus") && !file.bonus) override.bonus = null;
		if (given.includes("drop") && !file.drop) override.drop = false;
		const ownMarks = Boolean(override.marks && Object.keys(override.marks).length);
		if (!ownMarks && !override.bonus && !override.drop && (override.weight ?? 1) === 1) delete overrides[column];
		else overrides[column] = override;
		next = { ...next, overrides };
		const mode: ScoringMode | null = file.drop ? "drop" : file.bonus === "all" ? "bonus-all" : file.bonus === "attempted" ? "bonus-attempted" : null;
		if (mode) next = applyScoringMode(next, column, mode);
	}
	return next;
}

export function KeyTab({ context, config, update, activeSet, setActiveSet }: { context: EvalContext; config: EvalConfig; update: Update; activeSet: string; setActiveSet: (name: string) => void }) {
	const { toast } = useApp();
	const confirm = useConfirm();
	const [typing, setTyping] = useState(false);
	const [masterOpen, setMasterOpen] = useState(false);
	const [importing, setImporting] = useState(false);
	const [downloading, setDownloading] = useState(false);
	const [renaming, setRenaming] = useState<string | null>(null);
	const fileRef = useRef<HTMLInputElement>(null);
	const gridRef = useRef<HTMLDivElement>(null);
	const questions = useMemo(() => {
		const byColumn = new Map(context.questions.map((question) => [question.column, question]));
		return config.questions.map((column) => byColumn.get(column) ?? { column, field: "", kind: "mcq", options: [], multi: false });
	}, [config.questions, context.questions]);
	const names = setNames(config);
	const answers = config.sets[activeSet]?.answers ?? {};
	const done = settledCount(config, activeSet);
	// The latest config, for an Undo that runs after later edits.
	const configRef = useRef(config);
	configRef.current = config;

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
	const setScoring = useCallback(
		(column: string, mode: ScoringMode) => {
			if (mode === "drop" || mode === "bonus-all" || mode === "bonus-attempted") {
				// A set whose only answer is this "any answer" key keeps it (applyScoringMode): say why.
				const keeping = onlyAnswerSets(configRef.current, column);
				if (keeping.length) {
					const label = `question ${questionLabel(column)}`;
					const sets = keeping.length === 1 ? `Set ${keeping[0]}` : `Sets ${keeping.slice(0, -1).join(", ")} and ${keeping[keeping.length - 1]}`;
					toast(
						"info",
						`${sets} ${keeping.length === 1 ? "keeps" : "keep"} "Any answer is correct" for ${label}`,
						`It is the only answer in ${keeping.length === 1 ? "that set" : "those sets"}; without any answer, ${keeping.length === 1 ? "its" : "their"} sheets would not be scored. It has no effect while ${label} is ${mode === "drop" ? "dropped" : "a bonus"}.`,
					);
				}
			}
			update((current) => applyScoringMode(current, column, mode, activeSet));
		},
		[activeSet, update, toast],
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
			const imported: ImportedKey = await importKey(context.dir, file);
			const importedSets = Object.entries(imported.sets);
			update((current) => {
				let sets = { ...current.sets };
				if (importedSets.length === 1) {
					const [, set] = importedSets[0];
					sets[activeSet] = { ...(sets[activeSet] ?? { map: {} }), answers: { ...set.answers }, map: sets[activeSet]?.map ?? {} };
				} else {
					for (const [name, set] of importedSets) sets = { ...sets, [name]: { answers: { ...set.answers }, map: sets[name]?.map ?? {} } };
				}
				return mergeImportedOverrides(
					{
						...current,
						sets,
						marks: imported.marks ?? current.marks,
						sections: imported.sections.length ? imported.sections : current.sections,
					},
					imported,
				);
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
	/** Delete a set: after a confirmation when it has answers, otherwise at once with Undo. */
	const removeSet = async (name: string) => {
		if (names.length < 2) return;
		const body = config.sets[name] ?? { answers: {}, map: {} };
		const keyed = Object.keys(body.answers).length > 0;
		if (keyed) {
			const ok = await confirm({ title: `Delete set ${name}?`, body: "Its answer key is removed. Sheets marked with this set will be reported as an unknown set.", confirmLabel: "Delete set", danger: true });
			if (!ok) return;
		}
		const position = names.indexOf(name);
		const wasDefault = config.defaultSet === name;
		const wasActive = activeSet === name;
		update((current) => {
			const sets = { ...current.sets };
			delete sets[name];
			return { ...current, sets, defaultSet: current.defaultSet === name ? null : current.defaultSet };
		});
		if (wasActive) setActiveSet(names[position + 1] ?? names[position - 1] ?? "A");
		if (keyed) return;
		const taken = (sets: EvalConfig["sets"]) => Object.keys(sets).some((other) => other.toLowerCase() === name.toLowerCase());
		toast("info", `Set ${name} deleted`, undefined, {
			label: "Undo",
			onClick: () => {
				if (taken(configRef.current.sets)) {
					toast("error", `Set ${name} could not be restored`, "A set with that name was added since.");
					return;
				}
				update((current) => {
					if (taken(current.sets)) return current;
					// Back at the same position, with its answers and column map.
					const entries = Object.entries(current.sets);
					entries.splice(Math.min(position, entries.length), 0, [name, body]);
					return { ...current, sets: Object.fromEntries(entries), defaultSet: wasDefault && !current.defaultSet ? name : current.defaultSet };
				});
				if (wasActive) setActiveSet(name);
			},
		});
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
	/** Undo for copy and clear: the set's answers as they were (if the set still exists). */
	const undoAnswers = (target: string) => {
		const previous = { ...(config.sets[target]?.answers ?? {}) };
		return { label: "Undo", onClick: () => update((current) => (current.sets[target] ? { ...current, sets: { ...current.sets, [target]: { ...current.sets[target], answers: previous } } } : current)) };
	};
	const copySet = (from: string) => {
		const undo = undoAnswers(activeSet);
		update((current) => ({ ...current, sets: { ...current.sets, [activeSet]: { answers: { ...(current.sets[from]?.answers ?? {}) }, map: current.sets[activeSet]?.map ?? {} } } }));
		toast("info", `Copied set ${from} into set ${activeSet}`, undefined, undo);
	};
	const clearSet = async () => {
		const target = activeSet;
		const ok = await confirm({ title: `Clear the key for set ${target}?`, body: "All answers in this set are removed.", confirmLabel: "Clear answers", danger: true });
		if (!ok) return;
		const undo = undoAnswers(target);
		applyAnswers({}, target, true);
		toast("info", `Cleared set ${target}`, undefined, undo);
	};
	/** The Excel template, filled with the key as it is on screen (saved or not). */
	const downloadTemplate = async () => {
		setDownloading(true);
		try {
			const file = await keyTemplateFile(context.dir, names, config);
			const link = document.createElement("a");
			link.href = URL.createObjectURL(file);
			link.download = `${context.name} - answer key.xlsx`;
			link.click();
			window.setTimeout(() => URL.revokeObjectURL(link.href), 10000);
		} catch (error) {
			toast("error", "The template could not be made", errorMessage(error));
		} finally {
			setDownloading(false);
		}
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
	// Bonus and dropped questions need no key.
	const missing = questions.filter((question) => answers[question.column] === undefined && !needsNoKey(config, question.column));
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
									<Button size="sm" icon={<FileArrowUp size={15} />} loading={importing || downloading} {...props}>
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
										<button type="button" onClick={() => (close(), void downloadTemplate())}>
											<DownloadSimple size={15} /> Download Excel template
										</button>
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
									const count = settledCount(config, name);
									const deletable = names.length > 1;
									const empty = !Object.keys(config.sets[name]?.answers ?? {}).length;
									return (
										<div key={name} className={`set-chip-wrap ${deletable ? "deletable" : ""}`}>
											<button type="button" role="tab" aria-selected={name === activeSet} className="chip set-chip" aria-pressed={name === activeSet} onClick={() => setActiveSet(name)}>
												{names.length > 1 || config.setColumn ? `Set ${name}` : "Key"}
												<span className="count">
													{count}/{config.questions.length}
												</span>
											</button>
											{deletable && (
												<button
													type="button"
													className="set-chip-delete"
													aria-label={`Delete set ${name}`}
													data-tip={`Delete set ${name}`}
													data-tip-desc={empty ? "This set has no answers yet. You can undo it." : "Removes this set and its answer key. Asks first."}
													onClick={() => void removeSet(name)}
												>
													<X size={11} weight="bold" />
												</button>
											)}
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
										<span className="muted small num">{group.items.filter(({ question }) => answers[question.column] !== undefined || needsNoKey(config, question.column)).length}/{group.items.length}</span>
									</h3>
									<div className="key-grid">
										{group.items.map(({ question, index }) => (
											<KeyCell
												key={question.column}
												index={index}
												question={question}
												value={answers[question.column]}
												override={config.overrides[question.column]}
												setLabel={names.length > 1 || config.setColumn ? activeSet : null}
												onChange={setAnswer}
												onOverride={setOverride}
												onScoring={setScoring}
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
						<>
							<GuideLink id="evaluate-sets" title="Sets (several paper versions)" newTab />
							<DefaultsButton
								onClick={() => restore([["setColumn", defaults.setColumn], ["defaultSet", defaults.defaultSet]])}
								isDefault={config.setColumn === defaults.setColumn && config.defaultSet === defaults.defaultSet}
								what="the set options"
							/>
						</>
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
	setLabel,
	onChange,
	onOverride,
	onScoring,
	onMove,
}: {
	index: number;
	question: QuestionMeta;
	value: AnswerValue | undefined;
	override: Override | undefined;
	/** The active set's name when the key has sets ("any answer" applies to it only). */
	setLabel: string | null;
	onChange: (column: string, value: AnswerValue | undefined) => void;
	onOverride: (column: string, patch: Override | null) => void;
	onScoring: (column: string, mode: ScoringMode) => void;
	onMove: (index: number) => void;
}) {
	const numeric = isNumeric(question);
	const mode = scoringMode(override, value);
	const parsed = numeric ? null : readOptionAnswer(value, question.options);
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
			onScoring(question.column, "any");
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
	// Only the scoring choice in effect is shown; weight and own marks do not
	// matter while the question is dropped.
	const dropped = mode === "drop";
	const bonus = mode === "bonus-all" || mode === "bonus-attempted";
	const badges: string[] = [];
	if (dropped) badges.push("Dropped");
	if (mode === "bonus-all") badges.push("Bonus");
	if (mode === "bonus-attempted") badges.push("Bonus if tried");
	if (!dropped && override?.weight && override.weight !== 1) badges.push(`×${override.weight}`);
	if (!dropped && hasMarks(override?.marks)) badges.push("Custom marks");
	// Bonus and dropped questions need no key.
	const keyed = value !== undefined || dropped || bonus;
	return (
		<div className={`key-cell ${keyed ? "keyed" : ""} ${dropped ? "dropped" : ""}`} tabIndex={0} data-q-index={index} onKeyDown={onKeyDown} aria-label={`Question ${questionLabel(question.column)}`}>
			<span className="key-num num">{questionLabel(question.column)}</span>
			{mode === "any" ? (
				<span className="badge accent">Any answer is correct</span>
			) : numeric ? (
				<NumericKey value={value === "*" ? undefined : value} onChange={(next) => onChange(question.column, next)} />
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
						{/* One scoring choice: picking one clears the others. */}
						<div role="group" aria-label="Scoring" className="scoring-group">
							<span className="scoring-heading" aria-hidden>
								SCORING
							</span>
							{SCORING_CHOICES.map((choice) => (
								<button
									key={choice.mode}
									type="button"
									role="menuitemradio"
									aria-checked={mode === choice.mode}
									className="scoring-choice"
									data-tip={choice.label}
									data-tip-desc={choice.help}
									data-tip-side="right"
									onClick={() => (close(), mode !== choice.mode && onScoring(question.column, choice.mode))}
								>
									<span className="scoring-check" aria-hidden>
										{mode === choice.mode && <Check size={14} weight="bold" />}
									</span>
									{choice.label}
									{choice.mode === "any" && setLabel && <span className="scoring-note">set {setLabel}</span>}
								</button>
							))}
						</div>
						<hr />
						{answer && answer.options.length > 1 && (
							<button type="button" onClick={() => (close(), onChange(question.column, writeOptionAnswer({ mode: answer.mode === "any" ? "all" : "any", options: answer.options }, question.options)))}>
								{answer.mode === "any" ? "Require all marked options" : "Accept any one of the marked options"}
							</button>
						)}
						{!dropped && (
							<button type="button" onClick={() => (close(), onOverride(question.column, { weight: (override?.weight ?? 1) === 2 ? 1 : 2 }))}>
								{(override?.weight ?? 1) === 2 ? "Count once" : "Count double"}
							</button>
						)}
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
				<input className="input" value={text} autoFocus maxLength={40} onFocus={(event) => event.currentTarget.select()} onChange={(event) => setText(event.target.value)} onKeyDown={(event) => event.key === "Enter" && submit()} />
			</Field>
		</Dialog>
	);
}

function MasterSheetDialog({ open, onClose, dir, onApply }: { open: boolean; onClose: () => void; dir: string; onApply: (answers: Record<string, AnswerValue>, message: string) => void }) {
	const { toast } = useApp();
	const [query, setQuery] = useState("");
	const [rows, setRows] = useState<SheetRow[]>([]);
	const [busy, setBusy] = useState<string | null>(null);
	// The batch's list is being prepared on this computer (ADR-056 stage 2): said, and asked again in a moment.
	const [preparing, setPreparing] = useState(false);
	const [retry, setRetry] = useState(0);
	useEffect(() => {
		if (!open) return;
		let live = true;
		const timer = window.setTimeout(() => {
			runSheets(dir, { q: query, limit: 40 })
				.then((response) => {
					if (!live) return;
					setRows(ready(response).sheets ?? []);
					setPreparing(false);
				})
				.catch((error) => {
					if (!live) return;
					setRows([]);
					const preparingNow = listError(error) instanceof ListPreparing;
					setPreparing(preparingNow);
					if (preparingNow) window.setTimeout(() => live && setRetry((value) => value + 1), 1500);
				});
		}, 160);
		return () => {
			live = false;
			window.clearTimeout(timer);
		};
	}, [dir, open, query, retry]);
	const pick = async (file: string) => {
		setBusy(file);
		try {
			const result = await keyFromSheet(dir, file);
			const notes = [result.blank.length ? `${result.blank.length} blank` : "", result.multi.length ? `${result.multi.length} with several marks (kept as multi-correct)` : "", result.invalid.length ? `${result.invalid.length} unreadable` : ""].filter(Boolean).join(", ");
			onApply(result.answers, `Key taken from ${file}${notes ? ` · ${notes}` : ""}`);
			onClose();
		} catch (error) {
			toast("error", "That sheet could not be used", errorMessage(listError(error)));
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
					{!rows.length && <p className="small muted">{preparing ? "The list of this batch is being prepared on this computer. It shows here in a moment." : "No sheets match."}</p>}
				</div>
			</div>
		</Dialog>
	);
}
