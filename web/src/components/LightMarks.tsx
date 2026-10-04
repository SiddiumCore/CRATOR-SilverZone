import { Fragment } from "react";
import { Check } from "@phosphor-icons/react";
import type { LightMarksLevel } from "../api/platform";
import { Segmented } from "../ui";
import table from "./light-marks/examples.json";

/*
 * The template setting "Light marks" (crator.review.lightMarks): how faint a
 * mark may be and still be read. The example bubbles are cut from a test scan
 * and examples.json says which of them each level reads; both are made by
 * src/tools/make_light_mark_examples.py with the real engine, and
 * tests/test_light_marks.py checks the table against it.
 */

const swatches = import.meta.glob("./light-marks/*.webp", { query: "?url", import: "default", eager: true }) as Record<string, string>;

type Example = { id: string; label: string; read: Record<LightMarksLevel, boolean>; src: string };

const EXAMPLES: Example[] = (table.examples as Array<Omit<Example, "src">>).map((example) => ({ ...example, src: swatches[`./light-marks/${example.id}.webp`] }));

export const LIGHT_MARK_LEVELS: Array<{ value: LightMarksLevel; label: string; description: string }> = [
	{ value: "standard", label: "Standard", description: "Reads filled, half-filled, ticked and crossed bubbles. Right for most sheets." },
	{ value: "sensitive", label: "Sensitive", description: "Also reads thin pen circles and faint strokes. Each one is flagged for you to check." },
	{ value: "very-sensitive", label: "Very sensitive", description: "Also reads very faint strokes and light smudges. Expect more sheets to check." },
];

export const DEFAULT_LIGHT_MARKS: LightMarksLevel = "standard";

/** The level of a stored value; anything unknown or missing is Standard, as in src/generic/fields.py. */
export function lightMarksLevel(value: unknown): LightMarksLevel {
	return LIGHT_MARK_LEVELS.some((level) => level.value === value) ? (value as LightMarksLevel) : DEFAULT_LIGHT_MARKS;
}

export function lightMarksLabel(level: LightMarksLevel): string {
	return LIGHT_MARK_LEVELS.find((item) => item.value === level)?.label ?? "Standard";
}

/** A template's review settings with this level (Standard is stored as no value). */
export function withLightMarks<T extends { lightMarks?: LightMarksLevel }>(review: T | undefined, level: LightMarksLevel): T {
	const { lightMarks: _previous, ...rest } = (review ?? {}) as T;
	return (level === DEFAULT_LIGHT_MARKS ? rest : { ...rest, lightMarks: level }) as T;
}

/** "Read up to faint scribble (9 of 13 examples from a test scan)." */
function ReadUpTo({ level }: { level: LightMarksLevel }) {
	const count = EXAMPLES.filter((example) => example.read[level]).length;
	const last = EXAMPLES[count - 1];
	if (!last) return <>{`None of the ${EXAMPLES.length} examples is read.`}</>;
	return (
		<>
			Read up to <strong className="lm-last">{last.label.toLowerCase()}</strong> ({count} of {EXAMPLES.length} examples from a test scan).
		</>
	);
}

/**
 * The level buttons, what the chosen level reads, and the example bubbles.
 * `layout="bar"` (the test window's Calibrate bar) puts the examples beside the
 * buttons and the explanation on one line under them, to keep the bar short.
 */
export function LightMarksPicker({ value, onChange, disabled, layout = "panel" }: { value: LightMarksLevel; onChange: (level: LightMarksLevel) => void; disabled?: boolean; layout?: "panel" | "bar" }) {
	const level = LIGHT_MARK_LEVELS.find((item) => item.value === value) ?? LIGHT_MARK_LEVELS[0];
	// Clicking the level already chosen changes nothing (no undo step, no re-test).
	const choose = (next: LightMarksLevel) => {
		if (next !== level.value) onChange(next);
	};
	const buttons = <Segmented size="sm" ariaLabel="Light marks" value={level.value} onChange={choose} options={LIGHT_MARK_LEVELS.map((item) => ({ value: item.value, label: item.label, disabled }))} />;
	if (layout === "bar") {
		return (
			<div className="light-marks in-bar">
				{buttons}
				<ExampleStrip level={level.value} />
				<p className="xsmall secondary-text light-marks-desc">
					{level.description}{" "}
					<span className="muted">
						<ReadUpTo level={level.value} />
					</span>
				</p>
			</div>
		);
	}
	return (
		<div className="light-marks">
			{buttons}
			<p className="xsmall secondary-text light-marks-desc">{level.description}</p>
			<figure className="lm-examples">
				<ExampleStrip level={level.value} />
				<figcaption className="xsmall muted">
					<ReadUpTo level={level.value} />
				</figcaption>
			</figure>
		</div>
	);
}

/** Example bubbles, strongest to faintest: the ones this level reads in teal, a line after the last one, the rest dimmed. */
function ExampleStrip({ level }: { level: LightMarksLevel }) {
	const label = lightMarksLabel(level);
	const count = EXAMPLES.filter((example) => example.read[level]).length;
	return (
		<ul className="lm-strip" aria-label={`Example marks, strongest to faintest, read at ${label}`}>
			{EXAMPLES.map((example, index) => {
				const read = example.read[level];
				return (
					<Fragment key={example.id}>
						{index === count && index > 0 && <li className="lm-cut" aria-hidden />}
						<li className={`lm-item ${read ? "read" : "unread"}`} data-tip={example.label} data-tip-desc={read ? `Read at ${label}.` : `Not read at ${label}.`}>
							<img src={example.src} alt={`${example.label}: ${read ? "read" : "not read"}`} width={34} height={34} draggable={false} />
							{read && (
								<span className="lm-tick" aria-hidden>
									<Check size={8} weight="bold" />
								</span>
							)}
						</li>
					</Fragment>
				);
			})}
		</ul>
	);
}
