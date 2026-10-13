import { Fragment } from "react";
import { Check, Flag } from "@phosphor-icons/react";
import type { LightMarksLevel, SecondMark } from "../api/platform";
import { Segmented } from "../ui";
import table from "./second-mark/examples.json";

export const DEFAULT_SECOND_MARK: SecondMark = "strong";
export const SECOND_MARK_VALUES: Array<{ value: SecondMark; label: string; description: string }> = [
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
	return SECOND_MARK_VALUES.find((item) => item.value === value)?.label ?? "Flag if strong";
}

export function withSecondMark<T extends { secondMark?: SecondMark }>(review: T | undefined, value: SecondMark): T {
	const { secondMark: _previous, ...rest } = (review ?? {}) as T;
	return (value === DEFAULT_SECOND_MARK ? rest : { ...rest, secondMark: value }) as T;
}

type Outcome = "one" | "flagged";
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
	flagged: "Shown to you",
};

export function SecondMarkPicker({
	value, level, onChange, disabled,
}: { value: SecondMark; level: LightMarksLevel; onChange: (value: SecondMark) => void; disabled?: boolean }) {
	const choice = SECOND_MARK_VALUES.find((item) => item.value === value) ?? SECOND_MARK_VALUES[1];
	const count = EXAMPLES.filter((example) => example.outcomes[choice.value][level] !== "one").length;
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
						const outcome = example.outcomes[choice.value][level];
						const description = OUTCOME_TEXT[outcome];
						return (
							<Fragment key={example.id}>
								{index === count && index > 0 && <li className="lm-cut sm-cut" aria-hidden />}
								<li className={"sm-item " + outcome} data-tip={example.label} data-tip-desc={description}>
									<span className="sm-picture">
										<img
											src={swatches["./second-mark/" + example.id + ".webp"]}
											alt={example.label + ": " + description}
											width={68} height={34} draggable={false}
										/>
										<span className="sm-veil" aria-hidden />
										<span className="sm-ring b" aria-hidden />
										{outcome !== "one" && <span className="sm-ring c" aria-hidden />}
										<span className="lm-tick sm-badge" aria-hidden>
											{outcome === "one" ? <Check size={8} weight="bold" /> : <Flag size={9} weight="fill" />}
										</span>
									</span>
									<span className="mark-outcome">{description}</span>
								</li>
							</Fragment>
						);
					})}
					{count === EXAMPLES.length && <li className="lm-cut sm-cut" aria-hidden />}
				</ul>
				<figcaption className="xsmall muted">
					Shows you {count} of these {EXAMPLES.length} examples.
				</figcaption>
			</figure>
		</div>
	);
}
