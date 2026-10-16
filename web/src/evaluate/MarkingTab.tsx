import { useEffect, useState } from "react";
import { Plus, Trash } from "@phosphor-icons/react";
import type { EvalConfig, EvalContext, Marks, Section } from "../api/evaluate";
import { useApp } from "../lib/store";
import { Button, DefaultsButton, Field, IconButton, Notice, Panel, Segmented, Switch } from "../ui";
import { evalDefaults, sameValue, useRestoreEvalDefaults } from "./defaults";
import { MARK_PRESETS, PARTIAL_OPTIONS, applyScoringMode, formatMarks, hasMarks, marksFor, maxMarks, newSection, parseRange, questionLabel, rangeText, sectionMax, sectionOwnMarks } from "./model";

type Update = (fn: (config: EvalConfig) => EvalConfig) => void;

export function MarkingTab({ context, config, update }: { context: EvalContext; config: EvalConfig; update: Update }) {
	const { toast } = useApp();
	const total = maxMarks(config);
	const hasMulti = context.questions.some((question) => question.multi || question.kind === "matrix");
	const setMarks = (marks: Marks) => update((current) => ({ ...current, marks }));
	const unassigned = config.questions.filter((column) => !config.sections.some((section) => section.questions.includes(column)));
	const defaults = evalDefaults(context);
	const restore = useRestoreEvalDefaults(config, update);
	// Without sections, section pass minimums and section tie-breaks point at nothing: they go too.
	const restoreSections = () => {
		const entries: Array<[string, unknown]> = [["sections", defaults.sections]];
		if (Object.keys(config.pass.sectionMin).length) entries.push(["pass.sectionMin", {}]);
		const tieBreak = config.ranking.tieBreak.filter((token) => !token.startsWith("section:"));
		if (tieBreak.length !== config.ranking.tieBreak.length) entries.push(["ranking.tieBreak", tieBreak]);
		restore(entries);
	};

	const addSection = () =>
		update((current) => {
			const free = current.questions.filter((column) => !current.sections.some((section) => section.questions.includes(column)));
			return { ...current, sections: [...current.sections, newSection(current, `Section ${current.sections.length + 1}`, free)] };
		});
	const split = (parts: number) =>
		update((current) => {
			const size = Math.ceil(current.questions.length / parts);
			const sections: Section[] = [];
			for (let index = 0; index < parts; index += 1) {
				const slice = current.questions.slice(index * size, (index + 1) * size);
				if (slice.length) sections.push(newSection(current, `Section ${String.fromCharCode(65 + index)}`, slice));
			}
			return { ...current, sections };
		});
	const setSection = (index: number, patch: Partial<Section>) =>
		update((current) => {
			const previousName = current.sections[index]?.name;
			const sections = current.sections.map((section, i) => (i === index ? { ...section, ...patch } : section));
			let next: EvalConfig = { ...current, sections };
			// Renaming keeps tie-breaks and section pass minimums pointing at the section.
			if (patch.name !== undefined && previousName && patch.name !== previousName) {
				const sectionMin = { ...current.pass.sectionMin };
				if (previousName in sectionMin) {
					sectionMin[patch.name] = sectionMin[previousName];
					delete sectionMin[previousName];
				}
				next = {
					...next,
					pass: { ...current.pass, sectionMin },
					ranking: { ...current.ranking, tieBreak: current.ranking.tieBreak.map((token) => (token === `section:${previousName}` ? `section:${patch.name}` : token)) },
				};
			}
			// A question belongs to one section: taking it here removes it elsewhere.
			if (patch.questions) {
				const taken = new Set(patch.questions);
				next = { ...next, sections: next.sections.map((section, i) => (i === index ? section : { ...section, questions: section.questions.filter((column) => !taken.has(column)) })) };
			}
			return next;
		});
	/** Remove a section; Undo puts it back at its place with its questions. */
	const removeSection = (index: number) => {
		const removed = config.sections[index];
		if (!removed) return;
		update((current) => ({ ...current, sections: current.sections.filter((_, i) => i !== index) }));
		toast("info", `${removed.name} removed`, undefined, {
			label: "Undo",
			onClick: () =>
				update((current) => {
					if (current.sections.some((section) => section.name.toLowerCase() === removed.name.toLowerCase())) return current;
					// Its questions come back to it (a question belongs to one section).
					const taken = new Set(removed.questions);
					const sections = current.sections.map((section) => ({ ...section, questions: section.questions.filter((column) => !taken.has(column)) }));
					sections.splice(Math.min(index, sections.length), 0, removed);
					return { ...current, sections };
				}),
		});
	};

	return (
		<div className="eval-columns">
			<div className="col gap-5">
				<Panel
					title="Marks per question"
					subtitle="Applies to every question unless a section or question sets its own."
					actions={<DefaultsButton onClick={() => restore([["marks", defaults.marks]])} isDefault={sameValue(config.marks, defaults.marks)} what="the marks per question" />}
				>
					<div className="col gap-4">
						<div className="preset-row" role="group" aria-label="Marking presets">
							{MARK_PRESETS.map((preset) => {
								const active = preset.marks.correct === config.marks.correct && preset.marks.wrong === config.marks.wrong && config.marks.blank === 0;
								return (
									<button key={preset.label} type="button" className="chip" aria-pressed={active} title={preset.hint} onClick={() => setMarks({ ...preset.marks, multi: config.marks.multi })}>
										{preset.label}
									</button>
								);
							})}
						</div>
						<MarksEditor marks={config.marks} onChange={setMarks} />
					</div>
				</Panel>

				<Panel
					title="Sections"
					subtitle="Group questions to report section scores, give a section its own marks or a partial-marking rule, or limit attempts."
					actions={
						<>
							{!config.sections.length && (
								<>
									<Button size="sm" variant="ghost" onClick={() => split(2)}>
										Split in 2
									</Button>
									<Button size="sm" variant="ghost" onClick={() => split(3)}>
										3
									</Button>
									<Button size="sm" variant="ghost" onClick={() => split(4)}>
										4
									</Button>
								</>
							)}
							<Button size="sm" icon={<Plus size={14} />} onClick={addSection}>
								Add section
							</Button>
							<DefaultsButton onClick={restoreSections} isDefault={sameValue(config.sections, defaults.sections)} what="the sections" />
						</>
					}
				>
					{config.sections.length ? (
						<div className="col gap-3">
							{config.sections.map((section, index) => (
								<SectionCard
									key={index}
									section={section}
									questions={config.questions}
									defaultMarks={config.marks}
									showPartial={hasMulti}
									onChange={(patch) => setSection(index, patch)}
									onRemove={() => removeSection(index)}
								/>
							))}
							{unassigned.length > 0 && (
								<Notice tone="info">
									Questions {rangeText(unassigned, config.questions)} are not in a section; they are scored with the default marks and reported as "General".
								</Notice>
							)}
						</div>
					) : (
						<p className="small muted">No sections: all {config.questions.length} questions are reported together.</p>
					)}
				</Panel>

				<OverridesPanel
					config={config}
					update={update}
					defaultsAction={<DefaultsButton onClick={() => restore([["overrides", defaults.overrides]])} isDefault={sameValue(config.overrides, defaults.overrides)} what="the question adjustments" />}
				/>
			</div>

			<aside className="col gap-5">
				<Panel title="Maximum score" flatHeader>
					<div className="col gap-2">
						<span className="eval-big num">{formatMarks(total).replace("+", "")}</span>
						<span className="small muted">
							{config.questions.length} questions
							{config.sections.length ? ` in ${config.sections.length} section${config.sections.length === 1 ? "" : "s"}` : ""}
						</span>
						{config.sections.length > 0 && (
							<div className="col gap-1">
								{config.sections.map((section) => (
									<div key={section.name} className="row between small">
										<span className="truncate">{section.name}</span>
										<span className="num muted">{sectionMax(config, section)}</span>
									</div>
								))}
							</div>
						)}
					</div>
				</Panel>
				<Panel title="Totals" flatHeader actions={<DefaultsButton onClick={() => restore([["totals", defaults.totals]])} isDefault={sameValue(config.totals, defaults.totals)} what="the totals settings" />}>
					<div className="col gap-4">
						<Switch
							checked={config.totals.floor === 0}
							onChange={(on) => update((current) => ({ ...current, totals: { ...current.totals, floor: on ? 0 : null } }))}
							label="Never below zero"
							description="Negative marking cannot take a student's total under 0."
						/>
						<Field label="Grace marks" help={config.totals.grace.mode === "to_pass" ? "Added only when they lift a student to the pass mark." : config.totals.grace.mode === "uniform" ? "Added to every student's total." : "No grace marks."}>
							<div className="row wrap">
								<Segmented
									size="sm"
									value={config.totals.grace.mode}
									onChange={(mode) => update((current) => ({ ...current, totals: { ...current.totals, grace: { ...current.totals.grace, mode } } }))}
									options={[
										{ value: "none", label: "None" },
										{ value: "uniform", label: "Everyone" },
										{ value: "to_pass", label: "To pass" },
									]}
								/>
								{config.totals.grace.mode !== "none" && (
									<DecimalInput value={config.totals.grace.marks} normalize={(marks) => Math.max(0, marks)} onChange={(marks) => update((current) => ({ ...current, totals: { ...current.totals, grace: { ...current.totals.grace, marks: marks ?? 0 } } }))} ariaLabel="Grace marks" />
								)}
							</div>
						</Field>
					</div>
				</Panel>
			</aside>
		</div>
	);
}

export function MarksEditor({ marks, onChange, compact }: { marks: Marks; onChange: (marks: Marks) => void; compact?: boolean }) {
	return (
		<div className={`marks-editor ${compact ? "compact" : ""}`}>
			<Field label="Correct">
				<DecimalInput value={marks.correct} min={0} onChange={(value) => onChange({ ...marks, correct: value ?? marks.correct })} ariaLabel="Marks for a correct answer" tone="ok" />
			</Field>
			<Field label="Wrong">
				<DecimalInput value={marks.wrong} normalize={(value) => -Math.abs(value)} onChange={(value) => onChange({ ...marks, wrong: value ?? 0 })} ariaLabel="Marks for a wrong answer" tone="bad" />
			</Field>
			<Field label="Left blank">
				<DecimalInput value={marks.blank} onChange={(value) => onChange({ ...marks, blank: value ?? 0 })} ariaLabel="Marks for a blank answer" />
			</Field>
			<Field label="Several options marked">
				<Segmented
					size="sm"
					value={marks.multi}
					onChange={(multi) => onChange({ ...marks, multi })}
					options={[
						{ value: "wrong", label: "Wrong" },
						{ value: "blank", label: "Blank" },
					]}
				/>
			</Field>
		</div>
	);
}

/** A free numeric input that accepts decimals and negatives, committing on blur/Enter. ``normalize`` turns a typed
 * number into the value stored (a weight of 0 becomes 1), and the box then shows that value. */
export function DecimalInput({ value, onChange, ariaLabel, tone, placeholder, allowEmpty, min, max, disabled, normalize }: { value: number | null; onChange: (value: number | null) => void; ariaLabel: string; tone?: "ok" | "bad"; placeholder?: string; allowEmpty?: boolean; min?: number; max?: number; disabled?: boolean; normalize?: (value: number) => number | null }) {
	const shown = (next: number | null) => (next === null ? "" : String(next));
	const [text, setText] = useState(shown(value));
	useEffect(() => setText(shown(value)), [value]);
	const commit = () => {
		const trimmed = text.trim();
		if (!trimmed) {
			if (allowEmpty) onChange(null);
			// An emptied required number goes back to its value instead of silently becoming 0.
			setText(shown(allowEmpty ? null : value));
			return;
		}
		const parsed = Number(trimmed.replace("−", "-"));
		if (!Number.isFinite(parsed)) {
			setText(shown(value));
			return;
		}
		const clamped = Math.min(max ?? Infinity, Math.max(min ?? -Infinity, parsed));
		const stored = normalize ? normalize(clamped) : clamped;
		onChange(stored);
		// Show what is stored, even when the parent's value does not change.
		setText(shown(stored));
	};
	return (
		<input
			className={`input num decimal-input ${tone ?? ""}`}
			value={text}
			inputMode="decimal"
			aria-label={ariaLabel}
			placeholder={placeholder}
			disabled={disabled}
			onChange={(event) => setText(event.target.value)}
			onBlur={commit}
			onKeyDown={(event) => event.key === "Enter" && commit()}
		/>
	);
}

function SectionCard({ section, questions, defaultMarks, showPartial, onChange, onRemove }: { section: Section; questions: string[]; defaultMarks: Marks; showPartial: boolean; onChange: (patch: Partial<Section>) => void; onRemove: () => void }) {
	const [range, setRange] = useState(rangeText(section.questions, questions));
	useEffect(() => setRange(rangeText(section.questions, questions)), [section.questions, questions]);
	const commitRange = () => {
		const parsed = parseRange(range, questions);
		onChange({ questions: parsed });
	};
	const partial = PARTIAL_OPTIONS.find((option) => option.value === section.partial) ?? PARTIAL_OPTIONS[0];
	const own = sectionOwnMarks(section);
	return (
		<div className="section-card">
			<div className="section-card-head">
				<input className="input section-name" value={section.name} aria-label="Section name" onChange={(event) => onChange({ name: event.target.value })} />
				<span className="small muted num">{section.questions.length} questions</span>
				<IconButton label="Remove section" size="sm" onClick={onRemove}>
					<Trash size={14} />
				</IconButton>
			</div>
			<div className="section-card-body">
				<Field label="Questions" help={`e.g. 1-25, 31. Currently ${rangeText(section.questions, questions) || "none"}.`}>
					<input className="input" value={range} onChange={(event) => setRange(event.target.value)} onBlur={commitRange} onKeyDown={(event) => event.key === "Enter" && commitRange()} />
				</Field>
				<div className="col gap-2">
					<Switch
						checked={own}
						onChange={(on) => onChange({ ownMarks: on, marks: on ? { ...(hasMarks(section.marks) ? section.marks : defaultMarks) } : null })}
						label="Own marks"
						description={own ? undefined : `Uses the default ${formatMarks(defaultMarks.correct)} / ${formatMarks(defaultMarks.wrong)}`}
					/>
					{own && hasMarks(section.marks) && <MarksEditor compact marks={section.marks} onChange={(marks) => onChange({ marks, ownMarks: true })} />}
				</div>
				<div className="grid-2">
					{showPartial && (
						<Field label="Multi-correct questions" help={partial.help}>
							<select className="input" value={section.partial} onChange={(event) => onChange({ partial: event.target.value as Section["partial"] })}>
								{PARTIAL_OPTIONS.map((option) => (
									<option key={option.value} value={option.value}>
										{option.label}
									</option>
								))}
							</select>
						</Field>
					)}
					<Field label="Attempt limit" help={section.attemptLimit ? `Only the first ${section.attemptLimit} attempted questions count.` : "Students may attempt every question."}>
						<DecimalInput value={section.attemptLimit} allowEmpty min={1} placeholder="No limit" ariaLabel="Attempt limit" normalize={(value) => (value > 0 ? Math.round(value) : null)} onChange={(value) => onChange({ attemptLimit: value })} />
					</Field>
				</div>
			</div>
		</div>
	);
}

function OverridesPanel({ config, update, defaultsAction }: { config: EvalConfig; update: Update; defaultsAction?: React.ReactNode }) {
	const entries = Object.entries(config.overrides);
	const [adding, setAdding] = useState("");
	return (
		<Panel title="Question adjustments" subtitle="Bonus, dropped, weighted or custom-marked questions. You can also set these from a question's menu in the answer key." actions={defaultsAction}>
			<div className="col gap-3">
				{entries.length ? (
					<div className="override-list">
						{entries.map(([column, override]) => (
							<div key={column} className="override-row">
								<span className="strong num">Q{questionLabel(column)}</span>
								<select
									className="input sm"
									value={override.drop ? "drop" : override.bonus ? `bonus-${override.bonus}` : "score"}
									aria-label="Treatment"
									onChange={(event) => {
										const value = event.target.value;
										// One choice: bonus and drop also remove an "any answer is correct" key from every set.
										if (value === "drop" || value === "bonus-all" || value === "bonus-attempted") update((current) => applyScoringMode(current, column, value));
										else update((current) => ({ ...current, overrides: { ...current.overrides, [column]: { ...override, drop: false, bonus: null } } }));
									}}
								>
									<option value="score">Scored normally</option>
									<option value="bonus-all">Bonus for everyone</option>
									<option value="bonus-attempted">Bonus if attempted</option>
									<option value="drop">Dropped</option>
								</select>
								{/* A dropped question is not scored: its weight and own marks do not apply. */}
								<label className="row small" style={{ gap: 6 }}>
									Weight
									<DecimalInput value={override.weight ?? 1} ariaLabel="Weight" disabled={override.drop} normalize={(weight) => (weight > 0 ? weight : 1)} onChange={(weight) => update((current) => ({ ...current, overrides: { ...current.overrides, [column]: { ...override, weight: weight ?? 1 } } }))} />
								</label>
								<Switch checked={hasMarks(override.marks)} disabled={override.drop} onChange={(on) => update((current) => ({ ...current, overrides: { ...current.overrides, [column]: { ...override, marks: on ? { ...marksFor(current, column) } : null } } }))} label="Own marks" />
								<IconButton
									label="Remove adjustment"
									size="sm"
									onClick={() =>
										update((current) => {
											const overrides = { ...current.overrides };
											delete overrides[column];
											return { ...current, overrides };
										})
									}
								>
									<Trash size={14} />
								</IconButton>
								{hasMarks(override.marks) && !override.drop && (
									<div className="override-marks">
										<MarksEditor compact marks={override.marks} onChange={(marks) => update((current) => ({ ...current, overrides: { ...current.overrides, [column]: { ...override, marks } } }))} />
									</div>
								)}
							</div>
						))}
					</div>
				) : (
					<p className="small muted">No adjustments.</p>
				)}
				<div className="row">
					<select className="input sm" value={adding} aria-label="Question to adjust" onChange={(event) => setAdding(event.target.value)} style={{ maxWidth: 200 }}>
						<option value="">Choose a question…</option>
						{config.questions
							.filter((column) => !config.overrides[column])
							.map((column) => (
								<option key={column} value={column}>
									Question {questionLabel(column)}
								</option>
							))}
					</select>
					<Button
						size="sm"
						icon={<Plus size={14} />}
						disabled={!adding}
						onClick={() => {
							// Starts neutral ("Scored normally", weight 1): the user picks the change. An
							// untouched row has no effect and is dropped when the settings are saved.
							update((current) => ({ ...current, overrides: { ...current.overrides, [adding]: { bonus: null, drop: false, weight: 1, marks: null } } }));
							setAdding("");
						}}
					>
						Add
					</Button>
				</div>
			</div>
		</Panel>
	);
}
