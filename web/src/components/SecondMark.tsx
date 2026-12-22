import { Fragment } from "react";
import { Check, Flag } from "@phosphor-icons/react";
import type { LightMarksLevel, SecondMark } from "../api/platform";
import { Segmented } from "../ui";
import table from "./second-mark/examples.json";

export const DEFAULT_SECOND_MARK: SecondMark = "decide";
export const SECOND_MARK_VALUES: Array<{ value: SecondMark; label: string; description: string }> = [
	{
		value: "decide", label: "Decide",
		// One line on the Process screen (ADR-067); the rules themselves are in the Guide (Second mark: Decide).
		description: "Answers every question by the team's marking rules, and never stops to ask. The Guide lists the rules.",
	},
	{
		value: "ignore", label: "Ignore it",
		description: "Keeps the darker answer when the other mark is clearly lighter. "
			+ "If the marks look alike, or the darker answer looks crossed out, it still shows you the question.",
	},
	{
		value: "strong", label: "Flag if strong",
		description: "Shows you the question if the second mark is dark enough to be an answer. Small dots and ticks are left out.",
	},
	{
		value: "always", label: "Always flag",
		description: "Shows you questions with a second mark it can see, even a small dot or tick. "
			+ "More to check, fewer misses. Very small or faint marks can still be missed.",
	},
];

/** Stored defaults match src/generic/fields.py. */
export function secondMark(value: unknown): SecondMark {
	return SECOND_MARK_VALUES.some((item) => item.value === value) ? value as SecondMark : DEFAULT_SECOND_MARK;
}

export function secondMarkLabel(value: SecondMark): string {
	return SECOND_MARK_VALUES.find((item) => item.value === value)?.label ?? "Decide";
}

export function withSecondMark<T extends { secondMark?: SecondMark }>(review: T | undefined, value: SecondMark): T {
	const { secondMark: _previous, ...rest } = (review ?? {}) as T;
	return (value === DEFAULT_SECOND_MARK ? rest : { ...rest, secondMark: value }) as T;
}

/** "one": only the first mark counts; "both": both marks count (Decide); "flagged": the question is shown to you. */
type Outcome = "one" | "both" | "flagged";
type Example = { id: string; label: string; outcomes: Record<SecondMark, Record<LightMarksLevel, Outcome>> };
const EXAMPLE_LABELS: Record<string, string> = {
	"two-fills": "Two filled bubbles",
	"lighter-fill": "Filled bubble and one a little lighter",
	"crossed-fill": "Filled bubble and crossed-out filled bubble",
	"tick-tail": "Tick with its tail in the next bubble",
	"half-fill": "Filled bubble and half-filled bubble",
	"light-pencil": "Filled bubble and one much lighter",
	tick: "Filled bubble and small, thin tick",
	dot: "Filled bubble and small dot",
};
/** Why Decide counts what it counts in each picture (ADR-072): the tooltip and the picture's description. */
const DECIDE_REASONS: Record<string, string> = {
	"two-fills": "Both count: they are filled alike.",
	"lighter-fill": "Both count: the second is only a little lighter.",
	"crossed-fill": "One counts: the bubble that is not crossed out.",
	"tick-tail": "One counts: the bubble with the corner of the tick. The tail is not an answer.",
	"half-fill": "One counts: the full bubble. The other is clearly less filled.",
	"light-pencil": "One counts: the dark bubble. The other is clearly lighter.",
	tick: "One counts: the filled bubble. Only a tick about as dark as the fill counts beside it.",
	dot: "One counts: the filled bubble. Small dots beside it are left out.",
};
const EXAMPLES = (table.examples as Example[]).map((example) => ({ ...example, label: EXAMPLE_LABELS[example.id] }));
const swatches = import.meta.glob("./second-mark/*.webp", { query: "?url", import: "default", eager: true }) as Record<string, string>;
const OUTCOME_TEXT: Record<Outcome, string> = {
	one: "Counted",
	both: "Both count",
	flagged: "Shown to you",
};
const DECIDE_TEXT: Record<Outcome, string> = { ...OUTCOME_TEXT, one: "One counts" };

export function SecondMarkPicker({
	value, level, onChange, disabled,
}: { value: SecondMark; level: LightMarksLevel; onChange: (value: SecondMark) => void; disabled?: boolean }) {
	const choice = SECOND_MARK_VALUES.find((item) => item.value === value) ?? SECOND_MARK_VALUES[0];
	const decide = choice.value === "decide";
	// Decide reads every mark itself, at every Light marks level (src/engine/decide.py).
	const outcome = (example: Example) => example.outcomes[choice.value][decide ? "standard" : level];
	const count = EXAMPLES.filter((example) => outcome(example) !== "one").length;
	const texts = decide ? DECIDE_TEXT : OUTCOME_TEXT;
	return (
		<div className="second-mark">
			<Segmented
				size="sm" ariaLabel="Second mark" value={choice.value}
				onChange={(next) => next !== choice.value && onChange(next)} disabled={disabled}
				options={SECOND_MARK_VALUES.map((item) => ({ value: item.value, label: item.label }))}
			/>
			<p className="xsmall secondary-text">{choice.description}</p>
			<figure className="lm-examples">
				<ul
					className="lm-strip sm-strip"
					aria-label="Examples of two marks in one question"
				>
					{EXAMPLES.map((example, index) => {
						const result = outcome(example);
						const outcomeText = texts[result];
						const description = decide ? DECIDE_REASONS[example.id] : outcomeText;
						return (
							<Fragment key={example.id}>
								{!decide && index === count && index > 0 && <li className="lm-cut sm-cut" aria-hidden />}
								<li className={"sm-item " + result} data-tip={example.label} data-tip-desc={description}>
									<span className="sm-picture">
										<img
											src={swatches["./second-mark/" + example.id + ".webp"]}
											alt={example.label + ": " + description}
											width={68} height={34} draggable={false}
										/>
										<span className="sm-veil" aria-hidden />
										<span className="sm-ring b" aria-hidden />
										{result !== "one" && <span className="sm-ring c" aria-hidden />}
										<span className="lm-tick sm-badge" aria-hidden>
											{result === "flagged" ? <Flag size={9} weight="fill" /> : <Check size={8} weight="bold" />}
										</span>
									</span>
									<span className="mark-outcome">{outcomeText}</span>
								</li>
							</Fragment>
						);
					})}
					{!decide && count === EXAMPLES.length && <li className="lm-cut sm-cut" aria-hidden />}
				</ul>
				<figcaption className="xsmall muted">
					{decide
						? `Counts both marks in ${count} of these ${EXAMPLES.length} examples and never shows you the question.`
						: `Shows you ${count} of these ${EXAMPLES.length} examples.`}
				</figcaption>
			</figure>
		</div>
	);
}
