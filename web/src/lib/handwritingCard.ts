/**
 * Settings > Processing defaults > Graphics card (ADR-059): whether offline handwriting may be read on the
 * computer's graphics card. Read from the stored preferences so that every way of starting a reading follows it
 * (the Process screen and Results' "Read handwriting again"), without passing it through each screen.
 */

/** The value the agent takes ("handwritingDevice"): "auto" unless the stored setting says Off. */
export function storedCardChoice(): "auto" | "off" {
	try {
		const raw = window.localStorage.getItem("crator-prefs-v2"); // lib/store.tsx PREFS_KEY
		const prefs = raw ? (JSON.parse(raw) as { handwritingCard?: unknown }) : null;
		return prefs?.handwritingCard === "off" ? "off" : "auto";
	} catch {
		return "auto";
	}
}

/** The two choices, in the words of the Settings screen and the Guide. */
export const CARD_OPTIONS: Array<{ value: "auto" | "off"; label: string; tip: string; tipDesc: string }> = [
	{
		value: "auto",
		label: "Automatic",
		tip: "Automatic",
		tipDesc: "Offline handwriting is read on this computer's graphics card when it has one CRATOR can use, and on the processor otherwise.",
	},
	{ value: "off", label: "Off", tip: "Off", tipDesc: "Offline handwriting is always read on the processor." },
];
