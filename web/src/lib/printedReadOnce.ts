/**
 * Settings > Processing defaults > Printed values read once (ADR-061): whether printed values ticked "The same print
 * on many sheets: read it once" in their template are read once per print. Read from the stored preferences so that
 * every way of starting a reading follows it (the Process screen and Results' "Read handwriting again").
 */

/** The value the agent takes ("printedReadOnce"): "on" unless the stored setting says Off. */
export function storedReadOnceChoice(): "on" | "off" {
	try {
		const raw = window.localStorage.getItem("crator-prefs-v2"); // lib/store.tsx PREFS_KEY
		const prefs = raw ? (JSON.parse(raw) as { printedReadOnce?: unknown }) : null;
		return prefs?.printedReadOnce === "off" ? "off" : "on";
	} catch {
		return "on";
	}
}

/** The two choices, in the words of the Settings screen and the Guide. */
export const READ_ONCE_OPTIONS: Array<{ value: "on" | "off"; label: string; tip: string; tipDesc: string }> = [
	{
		value: "on",
		label: "As set in the template",
		tip: "As set in the template",
		tipDesc: "A printed value ticked “The same print on many sheets: read it once” is learned from several sheets and its reading given to every other sheet with exactly the same print and nothing written on it.",
	},
	{ value: "off", label: "Off", tip: "Off", tipDesc: "Every printed value is read on every sheet, whatever the template says." },
];

/** The drawer's verdict for one printed value (``/api/drawer/read-once``). */
export type ReadOnceVerdict = { name: string; ok: boolean; reason: string };
