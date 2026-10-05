import { useRef } from "react";
import { ArrowDown, ArrowUp, Plus, Trash, X } from "@phosphor-icons/react";
import type { EvalConfig, EvalContext } from "../api/evaluate";
import { Button, DefaultsButton, Field, IconButton, Panel, Segmented, Switch } from "../ui";
import { evalDefaults, sameValue, useRestoreEvalDefaults } from "./defaults";
import { DecimalInput } from "./MarkingTab";
import { GRADE_PRESETS, RANK_METHODS, TIE_BREAKS } from "./model";

type GradeBand = EvalConfig["grading"]["bands"][number];

type Update = (fn: (config: EvalConfig) => EvalConfig) => void;

export function GradingTab({ context, config, update }: { context: EvalContext; config: EvalConfig; update: Update }) {
	const bands = [...config.grading.bands].sort((a, b) => b.min - a.min);
	const setBands = (next: EvalConfig["grading"]["bands"]) => update((current) => ({ ...current, grading: { bands: next } }));
	const nonQuestion = context.columns.filter((column) => !config.questions.includes(column));
	const tieOptions = [...config.sections.map((section) => ({ value: `section:${section.name}`, label: `Higher ${section.name} marks` })), ...TIE_BREAKS];
	const ranking = config.ranking;
	const method = RANK_METHODS.find((item) => item.value === ranking.method) ?? RANK_METHODS[0];
	const defaults = evalDefaults(context);
	const restore = useRestoreEvalDefaults(config, update);
	// The new grade's label field takes focus once it is on screen.
	const focusBand = useRef<GradeBand | null>(null);
	// Also under an empty list: the first grade can be added without a preset.
	const addGrade = (
		<Button
			size="sm"
			variant="ghost"
			icon={<Plus size={14} />}
			onClick={() => {
				const next = addBand(bands);
				focusBand.current = next.find((band) => !bands.includes(band)) ?? null;
				setBands(next);
			}}
		>
			Add grade
		</Button>
	);

	return (
		<div className="eval-columns">
			<div className="col gap-5">
				<Panel
					title="Grades"
					subtitle="A student gets the first grade whose minimum percentage they reach."
					actions={
						<>
							<div className="preset-row">
								{GRADE_PRESETS.map((preset) => (
									<button key={preset.label} type="button" className="chip" onClick={() => setBands(preset.bands.map((band) => ({ ...band })))}>
										{preset.label}
									</button>
								))}
							</div>
							{/* The default is no grades, so this also replaces the former "No grades" chip. */}
							<DefaultsButton onClick={() => restore([["grading", defaults.grading]])} isDefault={sameValue(config.grading, defaults.grading)} what="the grades (none by default)" />
						</>
					}
				>
					{bands.length ? (
						<div className="col gap-2">
							<div className="band-row band-head xsmall muted">
								<span>Grade</span>
								<span>From</span>
								<span>To</span>
								<span />
							</div>
							{bands.map((band, index) => {
								const upper = index === 0 ? 100 : bands[index - 1].min;
								return (
									<div key={index} className="band-row">
										<input
											className="input"
											ref={(node) => {
												if (node && focusBand.current === band) {
													focusBand.current = null;
													node.focus();
													node.select();
												}
											}}
											value={band.grade}
											aria-label="Grade label"
											onChange={(event) => setBands(bands.map((item, i) => (i === index ? { ...item, grade: event.target.value } : item)))} />
										<span className="row" style={{ gap: 6 }}>
											<DecimalInput value={band.min} min={0} max={100} ariaLabel="Minimum percentage" onChange={(value) => setBands(bands.map((item, i) => (i === index ? { ...item, min: Math.max(0, Math.min(100, value ?? 0)) } : item)))} />
											<span className="muted small">%</span>
										</span>
										<span className="small muted num">{index === 0 ? "100%" : `below ${upper}%`}</span>
										<IconButton label="Remove grade" size="sm" onClick={() => setBands(bands.filter((_, i) => i !== index))}>
											<Trash size={14} />
										</IconButton>
									</div>
								);
							})}
							<div>{addGrade}</div>
						</div>
					) : (
						<div className="col gap-2">
							<p className="small muted">No grades. Pick a preset above or add your own.</p>
							<div>{addGrade}</div>
						</div>
					)}
				</Panel>

				<Panel
					title="Ranking"
					subtitle={`How tied totals are ranked: ${method.label.toLowerCase()} ranking gives ${method.example}.`}
					actions={
						<DefaultsButton
							onClick={() => restore([["ranking", defaults.ranking], ["percentile", defaults.percentile]])}
							isDefault={sameValue(config.ranking, defaults.ranking) && config.percentile === defaults.percentile}
							what="the ranking settings"
						/>
					}
				>
					<div className="col gap-4">
						<Segmented
							value={ranking.method}
							onChange={(value) => update((current) => ({ ...current, ranking: { ...current.ranking, method: value } }))}
							options={RANK_METHODS.map((item) => ({ value: item.value, label: item.label }))}
							ariaLabel="Ranking method"
						/>
						<Field label="Break ties by" help="Applied in order. Students still tied after these share a rank.">
							<div className="col gap-2">
								{ranking.tieBreak.map((token, index) => (
									<div key={token} className="tie-row">
										<span className="num muted small">{index + 1}</span>
										<span className="grow small">{tieOptions.find((item) => item.value === token)?.label ?? token}</span>
										<IconButton label="Move up" size="sm" disabled={index === 0} onClick={() => update((current) => ({ ...current, ranking: { ...current.ranking, tieBreak: move(current.ranking.tieBreak, index, -1) } }))}>
											<ArrowUp size={13} />
										</IconButton>
										<IconButton label="Move down" size="sm" disabled={index === ranking.tieBreak.length - 1} onClick={() => update((current) => ({ ...current, ranking: { ...current.ranking, tieBreak: move(current.ranking.tieBreak, index, 1) } }))}>
											<ArrowDown size={13} />
										</IconButton>
										<IconButton label="Remove" size="sm" onClick={() => update((current) => ({ ...current, ranking: { ...current.ranking, tieBreak: current.ranking.tieBreak.filter((item) => item !== token) } }))}>
											<X size={13} />
										</IconButton>
									</div>
								))}
								<select
									className="input sm"
									value=""
									aria-label="Add a tie-break"
									onChange={(event) => event.target.value && update((current) => ({ ...current, ranking: { ...current.ranking, tieBreak: [...current.ranking.tieBreak, event.target.value] } }))}
									style={{ maxWidth: 280 }}
								>
									<option value="">Add a tie-break…</option>
									{tieOptions
										.filter((item) => !ranking.tieBreak.includes(item.value))
										.map((item) => (
											<option key={item.value} value={item.value}>
												{item.label}
											</option>
										))}
								</select>
							</div>
						</Field>
						<div className="grid-2">
							<Field label="Rank within groups" help={ranking.groupBy ? `Students also get a rank inside each ${ranking.groupBy}.` : "One overall rank list."}>
								<select className="input" value={ranking.groupBy ?? ""} onChange={(event) => update((current) => ({ ...current, ranking: { ...current.ranking, groupBy: event.target.value || null } }))}>
									<option value="">No groups</option>
									{nonQuestion.map((column) => (
										<option key={column} value={column}>
											{column}
										</option>
									))}
								</select>
							</Field>
							<Field label="Percentile" help={config.percentile === "nta" ? "NTA: share of students scoring the same or lower." : "Mid-rank: ties count half."}>
								<Segmented
									size="sm"
									value={config.percentile}
									onChange={(value) => update((current) => ({ ...current, percentile: value }))}
									options={[
										{ value: "nta", label: "NTA" },
										{ value: "midrank", label: "Mid-rank" },
									]}
								/>
							</Field>
						</div>
					</div>
				</Panel>
			</div>

			<aside className="col gap-5">
				<Panel title="Pass mark" flatHeader actions={<DefaultsButton onClick={() => restore([["pass", defaults.pass]])} isDefault={sameValue(config.pass, defaults.pass)} what="the pass mark settings" />}>
					<div className="col gap-3">
						<Switch
							checked={config.pass.percent !== null}
							// Turning pass/fail off also clears hidden section minimums (they would keep it on).
							onChange={(on) => update((current) => ({ ...current, pass: on ? { ...current.pass, percent: 33 } : { percent: null, sectionMin: {} } }))}
							label="Report pass / fail"
						/>
						{config.pass.percent !== null && (
							<Field label="Pass at">
								<span className="row" style={{ gap: 6 }}>
									<DecimalInput value={config.pass.percent} min={0} max={100} ariaLabel="Pass percentage" onChange={(value) => update((current) => ({ ...current, pass: { ...current.pass, percent: Math.max(0, Math.min(100, value ?? 0)) } }))} />
									<span className="muted small">% of the maximum</span>
								</span>
							</Field>
						)}
						{config.pass.percent !== null && config.sections.length > 0 && (
							<Field label="Also needed in each section" help="Leave empty for no section minimum.">
								<div className="col gap-2">
									{config.sections.map((section) => (
										<div key={section.name} className="row between small">
											<span className="truncate">{section.name}</span>
											<span className="row" style={{ gap: 6 }}>
												<DecimalInput
													value={config.pass.sectionMin[section.name] ?? null}
													allowEmpty
													min={0}
													max={100}
													placeholder="-"
													ariaLabel={`Minimum percentage in ${section.name}`}
													onChange={(value) =>
														update((current) => {
															const sectionMin = { ...current.pass.sectionMin };
															if (value === null) delete sectionMin[section.name];
															else sectionMin[section.name] = Math.max(0, Math.min(100, value));
															return { ...current, pass: { ...current.pass, sectionMin } };
														})
													}
												/>
												<span className="muted">%</span>
											</span>
										</div>
									))}
								</div>
							</Field>
						)}
					</div>
				</Panel>
				<Panel
					title="Student details"
					flatHeader
					actions={
						defaults.studentColumns ? (
							<DefaultsButton onClick={() => restore([["studentColumns", defaults.studentColumns]])} isDefault={sameValue(config.studentColumns, defaults.studentColumns)} what="the student details" />
						) : undefined
					}
				>
					<StudentDetails columns={config.studentColumns} available={nonQuestion} update={update} />
				</Panel>
				<Panel title="Unreadable sheets" flatHeader actions={<DefaultsButton onClick={() => restore([["errorSheets", defaults.errorSheets]])} isDefault={config.errorSheets === defaults.errorSheets} what="the unreadable sheets setting" />}>
					<Segmented
						size="sm"
						value={config.errorSheets}
						onChange={(value) => update((current) => ({ ...current, errorSheets: value }))}
						options={[
							{ value: "exclude", label: "Leave out" },
							{ value: "absent", label: "Count as absent" },
						]}
					/>
					<p className="small muted" style={{ marginTop: 8 }}>
						Sheets whose markers could not be found. Fix them in Results first for a complete list.
					</p>
				</Panel>
			</aside>
		</div>
	);
}

/**
 * The student details, in order: the first is the title of each checked sheet and
 * report card, the next two are shown under it; the Excel file and the results table
 * show every one. Reordered like the tie-breaks; the template's other columns are
 * added with a click.
 */
function StudentDetails({ columns, available, update }: { columns: string[]; available: string[]; update: Update }) {
	const setColumns = (next: (current: string[]) => string[]) => update((current) => ({ ...current, studentColumns: next(current.studentColumns) }));
	const unused = available.filter((column) => !columns.includes(column));
	return (
		<div className="col gap-3">
			<p className="small muted">Shown at the top of checked sheets and in the reports (the first one in large type).</p>
			{columns.length ? (
				<ol className="col gap-2 student-details" role="list" aria-label="Student details, in order">
					{columns.map((column, index) => (
						<li key={column} className="tie-row">
							<span className="num muted small">{index + 1}</span>
							<span className="grow small truncate" title={column}>
								{column}
							</span>
							{index === 0 && <span className="badge accent">Title</span>}
							<IconButton label={`Move ${column} up`} size="sm" disabled={index === 0} onClick={() => setColumns((current) => move(current, index, -1))}>
								<ArrowUp size={13} />
							</IconButton>
							<IconButton label={`Move ${column} down`} size="sm" disabled={index === columns.length - 1} onClick={() => setColumns((current) => move(current, index, 1))}>
								<ArrowDown size={13} />
							</IconButton>
							<IconButton label={`Remove ${column}`} size="sm" onClick={() => setColumns((current) => current.filter((item) => item !== column))}>
								<X size={13} />
							</IconButton>
						</li>
					))}
				</ol>
			) : (
				<p className="small text-warning">None chosen: the reports show only the scan's file name. Add the roll number or the name.</p>
			)}
			{unused.length > 0 && (
				<div className="preset-row" role="group" aria-label="Add a student detail">
					{unused.map((column) => (
						<button key={column} type="button" className="chip" onClick={() => setColumns((current) => [...current, column])}>
							<Plus size={12} /> {column}
						</button>
					))}
				</div>
			)}
			<p className="xsmall muted">Checked sheets and report cards show the first three; the Excel file and the results table show them all.</p>
		</div>
	);
}

/** A new band at a free minimum: below the lowest band, or between the two lowest when the lowest is 0%. */
function addBand(bands: EvalConfig["grading"]["bands"]): EvalConfig["grading"]["bands"] {
	const sorted = [...bands].sort((a, b) => b.min - a.min);
	const lowest = sorted[sorted.length - 1];
	let min = lowest ? Math.max(0, lowest.min - 10) : 50;
	if (lowest && lowest.min <= 0) {
		const above = sorted[sorted.length - 2];
		min = above ? Math.round((above.min + lowest.min) / 2) : 50;
	}
	if (sorted.some((band) => band.min === min)) return bands;
	return [...sorted, { min, grade: "New" }].sort((a, b) => b.min - a.min);
}

function move<T>(items: T[], index: number, delta: number): T[] {
	const next = [...items];
	const target = index + delta;
	if (target < 0 || target >= next.length) return next;
	[next[index], next[target]] = [next[target], next[index]];
	return next;
}
