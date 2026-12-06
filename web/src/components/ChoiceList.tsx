import type { ReactNode } from "react";
import { Info } from "@phosphor-icons/react";
import { useApp } from "../lib/store";
import { handwritingRows, type RunPlan } from "../lib/handwriting";
import type { AiWhen, HandwritingMode } from "../lib/handwritingMode";
import type { TemplateSummary } from "../api/platform";

export type ChoiceOption<T extends string> = { value: T; label: string; line?: ReactNode; disabled?: boolean; tag?: string };

/**
 * A few choices as rows, each with the product's bubble (its selection language) and one short line under it
 * (ADR-067: the Process screen's handwriting choice, Settings' When AI checks the handwriting).
 */
export function ChoiceList<T extends string>({
	name, ariaLabel, value, options, onChange, disabled,
}: { name: string; ariaLabel: string; value: T; options: ChoiceOption<T>[]; onChange: (value: T) => void; disabled?: boolean }) {
	return (
		<div className="choice-list" role="radiogroup" aria-label={ariaLabel}>
			{options.map((option) => {
				const off = Boolean(disabled || option.disabled);
				const id = `${name}-${option.value}`;
				const chosen = option.value === value;
				return (
					<label key={option.value} htmlFor={id} className={`choice ${chosen ? "on" : ""} ${off ? "off" : ""}`}>
						<span className="bubble-check">
							<input id={id} type="radio" name={name} value={option.value} checked={chosen} disabled={off} onChange={() => onChange(option.value)} />
							<span className="bubble" aria-hidden />
						</span>
						<span className="choice-title">
							{option.label}
							{option.tag && <span className="choice-tag">{option.tag}</span>}
						</span>
						{option.line && <span className="choice-line">{option.line}</span>}
					</label>
				);
			})}
		</div>
	);
}

/**
 * Handwriting: With AI check / Without AI / Don't read (ADR-067), with the lines that apply to this template only
 * under it. `plan`: the run this choice makes for the template (null: Settings, any template).
 */
export function HandwritingChoice({
	plan, value, aiWhen, template, onChange, disabled, onAddKey,
}: {
	plan: RunPlan | null;
	value: HandwritingMode;
	aiWhen: AiWhen;
	template: TemplateSummary | null;
	onChange: (value: HandwritingMode) => void;
	disabled?: boolean;
	onAddKey?: () => void;
}) {
	const { ai } = useApp();
	const { rows, notes } = handwritingRows(plan, ai.configured, aiWhen, template);
	const options: ChoiceOption<HandwritingMode>[] = rows.map((row) => ({
		...row,
		line:
			row.value === "ai" && !ai.configured && onAddKey ? (
				<>
					{row.line}{" "}
					<button type="button" className="link-button" onClick={onAddKey}>
						Add an AI key
					</button>
				</>
			) : (
				row.line
			),
	}));
	const shown = plan ? plan.effective : value === "ai" && !ai.configured ? "computer" : value;
	return (
		<div className="col gap-2">
			<ChoiceList name="handwriting" ariaLabel={plan?.checksOnly ? "Corrections" : "Handwriting"} value={shown} options={options} onChange={onChange} disabled={disabled} />
			{notes.map((note) => (
				<p key={note} className="field-help hw-note">
					<Info size={13} weight="fill" aria-hidden />
					<span>{note}</span>
				</p>
			))}
		</div>
	);
}
