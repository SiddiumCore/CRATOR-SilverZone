import { useEffect, useMemo, useState } from "react";
import { checkReadOnce, type SourceRef } from "../api/drawer";
import type { Zone, ZoneOutput } from "../api/platform";
import { BubbleCheck } from "../ui";
import type { ReadOnceVerdict } from "../lib/printedReadOnce";

/**
 * A value's two reading choices that make a reading faster (ADR-061): "Do not read this value" (any value; every other
 * value is read as before) and, for a printed detail with its own box, "The same print on many sheets: read it once"
 * (a sheet gets the print's reading, not its own) with CRATOR's verdict on its print (names never; small print only as
 * a line of words).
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

export function ReadOnceChoice({ output, verdict, onChange, readOnly }: { output: ZoneOutput; verdict?: ReadOnceVerdict; onChange: (patch: Partial<ZoneOutput>) => void; readOnly?: boolean }) {
	const on = output.readOnce === true;
	const refused = on && verdict && !verdict.ok;
	return (
		<div className="col gap-1 read-once-choice">
			<BubbleCheck
				square
				checked={on}
				onChange={(next) => onChange({ readOnce: next ? true : undefined })}
				label="The same print on many sheets: read it once"
				disabled={readOnly || output.doNotRead === true}
			/>
			<span className={`xsmall ${refused ? "text-warning" : "muted"}`} data-read-once={refused ? "refused" : on ? "on" : "off"}>
				{refused
					? `Always read: ${verdict.reason}`
					: on
					? "Each print is learned from several sheets; every other sheet with exactly that print, and nothing written on the printed details, gets that reading, so now and then it gets back a space or a letter its own reading would have missed. The first two after that and every 20th are read anyway, as a check."
					: "Tick when this value is printed the same on many sheets (a subject, a class). Faster where the processor reads the handwriting (about a quarter on 4 to 8 processors); while a graphics card is in use every value is read, which is faster there. A sheet with that print and nothing written on it gets the print's reading, learned from several sheets, so now and then it gets back a space or a letter its own reading would have missed."}
			</span>
		</div>
	);
}

/** CRATOR's verdict on each printed value of a zone with its own box (asked again when the boxes change). */
export function useReadOnceVerdicts(zone: Zone, source: SourceRef | undefined): Record<string, ReadOnceVerdict> {
	const printed = zone.kind === "handwriting" && zone.printed === true;
	const values = useMemo(
		() => (zone.outputs ?? []).filter((output) => output.rect).map((output) => ({ name: output.name, rect: output.rect, charset: output.charset ?? zone.charset ?? "text" })),
		[zone.outputs, zone.charset],
	);
	const key = JSON.stringify(values);
	const [verdicts, setVerdicts] = useState<Record<string, ReadOnceVerdict>>({});
	useEffect(() => {
		if (!printed || !values.length || !(source?.draftId || source?.templateId)) {
			setVerdicts({});
			return;
		}
		let alive = true;
		const timer = window.setTimeout(() => {
			checkReadOnce({ ...source, values })
				.then((answer) => alive && setVerdicts(Object.fromEntries(answer.values.map((item) => [item.name, item]))))
				.catch(() => alive && setVerdicts({}));
		}, 300);
		return () => {
			alive = false;
			window.clearTimeout(timer);
		};
	}, [printed, key, source?.draftId, source?.templateId]); // eslint-disable-line react-hooks/exhaustive-deps
	return verdicts;
}
