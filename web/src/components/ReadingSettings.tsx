import { useId, type ReactNode } from "react";
import { CaretDown, CaretRight } from "@phosphor-icons/react";
import type { LightMarksLevel, SecondMark } from "../api/platform";
import { LightMarksPicker, lightMarksLabel } from "./LightMarks";
import { SecondMarkPicker, secondMarkLabel } from "./SecondMark";
import { useReadingDisclosure } from "./readingDisclosure";

/** What Unclear-mark sensitivity does, in the drawer and the test window (owner, 4 November 2026). */
export const UNCLEAR_MARK_HELP = "Asks you to check a mark that is almost on the line between filled and empty. It never changes an answer. Higher means more to check.";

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
	// Decide's rules read faint marks in questions themselves; Light marks still reads the codes (roll
	// number, paper type) and the standard reading, which every Decide sheet also has (owner, 4 November 2026).
	const decide = second === "decide";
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
					{`Light marks: ${lightMarksLabel(light)} · Second mark: ${decide ? "Decide (every answer by the marking rules)" : secondMarkLabel(second)}`}
				</p>
			)}
			<div id={`${id}-body`} className="reading-body" hidden={!open}>
				{children}
				<div className="reading-row">
					<div className="reading-label">
						<span className="field-label">Light marks</span>
						<span className="field-help">How faint a mark can be and still count. It only fills in blank answers.</span>
					</div>
					<div className="reading-controls" data-tip={disabledReason}>
						<LightMarksPicker value={light} onChange={onLightChange} disabled={disabled} />
						{decide && (
							<p className="xsmall secondary-text reading-note">
								With Decide: used for roll numbers and other codes, and for the standard reading (Intelligence off). The marking rules read faint marks in questions themselves.
							</p>
						)}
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
