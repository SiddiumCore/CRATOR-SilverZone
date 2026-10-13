import { Fragment } from "react";
import { Check, Flag } from "@phosphor-icons/react";
import type { LightMarksLevel, SecondMark } from "../api/platform";
import { Segmented } from "../ui";
import table from "./second-mark/examples.json";

export const DEFAULT_SECOND_MARK: SecondMark = "strong";
export const SECOND_MARK_VALUES: Array<{ value: SecondMark; label: string; description: string }> = [
	{
		value: "ignore", label: "Ignore it",
		description: "Keeps the usual reading and flags for a single mark, even if it spills beyond the ring. "
			+ "With two marks, reads the darkest when clearly darker; close darkness or crossing strokes keep a flag.",
	},
	{
		value: "strong", label: "Flag if strong",
		description: "Reads both and flags the answer when the second mark is dark enough to be an answer, "
			+ "such as a half-filled or badly erased one. Dots, ticks and faint strokes beside a filled bubble are ignored.",
	},
	{
		value: "always", label: "Always flag",
		description: "Flags clear lighter second marks, such as dots or ticks, that stand out from the usual print. "
			+ "Very small marks or marks over printed letters can be missed.",
	},
];

/** Stored defaults match src/generic/fields.py. */
export function secondMark(value: unknown): SecondMark {
	return SECOND_MARK_VALUES.some((item) => item.value === value) ? value as SecondMark : DEFAULT_SECOND_MARK;
}

export function withSecondMark<T extends { secondMark?: SecondMark }>(review: T | undefined, value: SecondMark): T {
	const { secondMark: _previous, ...rest } = (review ?? {}) as T;
	return (value === DEFAULT_SECOND_MARK ? rest : { ...rest, secondMark: value }) as T;
}

type Outcome = "one" | "flagged";
type Example = { id: string; label: string; outcomes: Record<SecondMark, Record<LightMarksLevel, Outcome>> };
const EXAMPLES = table.examples as Example[];
const swatches = import.meta.glob("./second-mark/*.webp", { query: "?url", import: "default", eager: true }) as Record<string, string>;
const OUTCOME_TEXT: Record<Outcome, string> = {
	one: "Reads B only.",
	flagged: "Flags the answer for you to check.",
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
					aria-label="Examples, strongest second mark first"
				>
					{EXAMPLES.map((example, index) => {
						const outcome = example.outcomes[choice.value][level];
						const description = OUTCOME_TEXT[outcome];
						return (
							<Fragment key={example.id}>
								{index === count && index > 0 && <li className="lm-cut sm-cut" aria-hidden />}
								<li className={"sm-item " + outcome} data-tip={example.label} data-tip-desc={description}>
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
								</li>
							</Fragment>
						);
					})}
					{count === EXAMPLES.length && <li className="lm-cut sm-cut" aria-hidden />}
				</ul>
				<figcaption className="xsmall muted">
					{count === 1
						? "Flags only: " + EXAMPLES.find((example) => example.outcomes[choice.value][level] === "flagged")?.label + "."
						: "Flags " + count + " of " + EXAMPLES.length + " examples from a test scan."}
				</figcaption>
			</figure>
		</div>
	);
}
