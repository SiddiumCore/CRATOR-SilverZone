import { Fragment } from "react";
import { Check, Flag } from "@phosphor-icons/react";
import type { LightMarksLevel, SecondMark } from "../api/platform";
import { Segmented } from "../ui";
import table from "./second-mark/examples.json";

export const DEFAULT_SECOND_MARK: SecondMark = "decide";
export const SECOND_MARK_VALUES: Array<{ value: SecondMark; label: string; description: string }> = [
	{
		value: "decide", label: "Decide",
		description: "Answers every question by the team's marking rules and never stops to ask. Two fills give both letters, "
			+ "and three or more marks at least half as dark as the darkest all count. Otherwise an erased fill beside a darker one, "
			+ "and a dot, a line, or a circle or curve drawn in another bubble, are left out; a tick counts, and a cross "
			+ "beside another mark cancels its bubble (alone it is the answer). A lighter mark nearly as dark as the answer "
			+ "counts when its pencil lines are sharp and is left out when they are smeared like an eraser's. Of two letters in "
			+ "pencil, a mark under 60% as dark as the other is left out (an erasure, a stray stroke, a light tick). No flags. "
			+ "Each sheet is also read the standard way (as Flag if strong): Results and the result files show the rules' answers "
			+ "while Intelligence is on (how a new batch opens) and the standard reading when it is off.",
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

/** "one": only the fill counts; "both": both marks count (Decide); "flagged": the question is shown to you. */
type Outcome = "one" | "both" | "flagged";
type Example = { id: string; label: string; outcomes: Record<SecondMark, Record<LightMarksLevel, Outcome>> };
const EXAMPLE_LABELS: Record<string, string> = {
	"two-fills": "Two filled bubbles",
	"crossed-fill": "Filled bubble and crossed-out answer",
	"half-fill": "Filled bubble and half-filled bubble",
	"light-pencil": "Filled bubble and light pencil mark",
	tick: "Filled bubble and tick",
	dot: "Filled bubble and small dot",
};
const EXAMPLES = (table.examples as Example[]).map((example) => ({ ...example, label: EXAMPLE_LABELS[example.id] }));
const swatches = import.meta.glob("./second-mark/*.webp", { query: "?url", import: "default", eager: true }) as Record<string, string>;
const OUTCOME_TEXT: Record<Outcome, string> = {
	one: "Counted",
	both: "Both count",
	flagged: "Shown to you",
};
const DECIDE_TEXT: Record<Outcome, string> = { ...OUTCOME_TEXT, one: "Fill only" };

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
					aria-label="Examples, darkest second mark first"
				>
					{EXAMPLES.map((example, index) => {
						const result = outcome(example);
						const description = texts[result];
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
									<span className="mark-outcome">{description}</span>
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
