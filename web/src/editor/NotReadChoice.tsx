import type { ZoneOutput } from "../api/platform";
import { BubbleCheck } from "../ui";

/**
 * "Do not read this value" (ADR-061): any value of a handwriting box; every other value is read as before. (Its
 * neighbour "The same print on many sheets: read it once" left with the printed values themselves: ADR-064.)
 */
export function NotReadChoice({ output, onChange, readOnly }: { output: ZoneOutput; onChange: (patch: Partial<ZoneOutput>) => void; readOnly?: boolean }) {
	const on = output.doNotRead === true;
	return (
		<div className="col gap-1 not-read-choice">
			<BubbleCheck square checked={on} onChange={(next) => onChange({ doNotRead: next ? true : undefined })} label="Do not read this value" disabled={readOnly} />
			{on && (
				<span className="xsmall muted">
					Never read, on this computer or with AI: its column is blank and marked not read. Its box stays, so every other value is read exactly as before.
				</span>
			)}
		</div>
	);
}
