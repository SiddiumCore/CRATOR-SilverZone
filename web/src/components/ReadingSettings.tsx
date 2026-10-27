import { useId, type ReactNode } from "react";
import { CaretDown, CaretRight } from "@phosphor-icons/react";
import type { LightMarksLevel, SecondMark } from "../api/platform";
import { LightMarksPicker, lightMarksLabel } from "./LightMarks";
import { SecondMarkPicker, secondMarkLabel } from "./SecondMark";
import { useReadingDisclosure } from "./readingDisclosure";

export function ReadingSettings({
	light, second, onLightChange, onSecondChange, disabled, disabledReason, actions, children,
}: {
	light: LightMarksLevel;
	second: SecondMark;
	onLightChange: (value: LightMarksLevel) => void;
	onSecondChange: (value: SecondMark) => void;
	disabled?: boolean;
	disabledReason?: string;
	actions?: ReactNode;
	children?: ReactNode;
}) {
	const [open, toggle] = useReadingDisclosure();
	const id = useId();
	// Decide reads every mark the team's rules count, however light: Light marks does not apply.
	const decide = second === "decide";
	const lightReason = decide ? "Not used with Decide: it counts every mark the marking rules count, however light." : disabledReason;
	return (
		<section className="reading-settings" aria-labelledby={`${id}-title`}>
			<div className="section-head">
				<h3 id={`${id}-title`}>
					<button type="button" className="reading-toggle" aria-expanded={open} aria-controls={`${id}-body`} onClick={toggle}>
						{open ? <CaretDown size={14} aria-hidden /> : <CaretRight size={14} aria-hidden />}
						How marks are read
					</button>
				</h3>
				{actions}
			</div>
			{!open && (
				<p className="xsmall secondary-text reading-summary">
					{decide ? "Second mark: Decide (every answer by the marking rules)" : `Light marks: ${lightMarksLabel(light)} · Second mark: ${secondMarkLabel(second)}`}
				</p>
			)}
			<div id={`${id}-body`} className="reading-body" hidden={!open}>
				{children}
				<div className="reading-row">
					<div className="reading-label">
						<span className="field-label">Light marks</span>
						<span className="field-help">How light a mark can be and still count.</span>
					</div>
					<div className="reading-controls" data-tip={lightReason}>
						<LightMarksPicker value={light} onChange={onLightChange} disabled={disabled || decide} />
					</div>
				</div>
				<div className="reading-row">
					<div className="reading-label">
						<span className="field-label">Second mark</span>
						<span className="field-help">When a question has more than one mark, or a mark that is hard to judge.</span>
					</div>
					<div className="reading-controls" data-tip={disabledReason}>
						<SecondMarkPicker value={second} level={light} onChange={onSecondChange} disabled={disabled} />
					</div>
				</div>
			</div>
		</section>
	);
}
