import type { Zone, ZoneOutput } from "../api/platform";

/** A handwriting value that may take one doubtful letter from another value of its box (src/generic/name_hint.py, ADR-062). */
export type HintedOutput = ZoneOutput & { hintFrom?: string };

/**
 * Whether a value can take a hint (the agent keeps `hintFrom` only then, fields.normalize_zone): an e-mail address
 * with its own box (the offline reader reads it) in a box set to AI that holds another value (AI reads both).
 */
export function canTakeHint(zone: Zone, output: ZoneOutput): boolean {
	const kind = output.charset ?? zone.charset ?? "text";
	const others = (zone.outputs ?? []).filter((item) => item.name !== output.name);
	return zone.engine !== "local" && !zone.printed && kind === "email" && Boolean(output.rect) && others.length > 0;
}

/** The values after one is renamed: a value that took its hint from the old name now takes it from the new one. */
export function renameHint(outputs: ZoneOutput[], from: string, to: string): ZoneOutput[] {
	if (from === to) return outputs;
	return outputs.map((item) => ((item as HintedOutput).hintFrom === from ? ({ ...item, hintFrom: to } as HintedOutput) : item));
}

/** The value whose reading may settle one doubtful letter of this e-mail address (none by default). */
export function HintFromField({ zone, output, onChange, readOnly }: { zone: Zone; output: ZoneOutput; onChange: (patch: Partial<ZoneOutput>) => void; readOnly?: boolean }) {
	const others = (zone.outputs ?? []).filter((item) => item.name !== output.name).map((item) => item.name);
	const current = (output as HintedOutput).hintFrom ?? "";
	const value = others.includes(current) ? current : "";
	return (
		<div className="col gap-1" data-hint-from>
			<select
				className="select sm"
				value={value}
				onChange={(event) => onChange({ hintFrom: event.target.value || undefined } as Partial<ZoneOutput>)}
				disabled={readOnly}
				aria-label={`Settle a doubtful letter of ${output.name} from`}
			>
				<option value="">No letter from another value</option>
				{others.map((name) => (
					<option key={name} value={name}>
						Settle a doubtful letter from {name}
					</option>
				))}
			</select>
			{value && (
				<span className="xsmall muted">
					After AI has read the sheet, one letter of the address that could be read two ways (such as c or s, u or v) is taken from {value}, only when AI and the
					offline reader both read that letter and the offline reader also saw the other one, and the rest of a word of {value} matches the address. A letter is
					never added or left out, digits and the part after @ are never changed, and each change is written in Review Notes. Not with AI read at once.
				</span>
			)}
		</div>
	);
}
