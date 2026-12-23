import type { FormLook } from "../api/platform";
import { formatNumber } from "./store";

/** When the agent is asked how the look at the first scans went (milliseconds). */
export const ASKING = {
	first: 250,  // a folder or template changed again meanwhile is not looked at
	again: 400,
	giveUp: 20_000,
};

/**
 * Asks the agent until the look is done, and tells each answer; returns how to stop (nothing is told after that). An
 * agent that fails, or takes too long, is not asked again: there is simply no warning.
 */
export function watchFormLook(ask: () => Promise<FormLook>, tell: (look: FormLook) => void, times = ASKING): () => void {
	let live = true;
	const begun = Date.now();
	let timer = setTimeout(function next() {
		ask()
			.then((look) => {
				if (!live) return;
				if (look.state === "done") tell(look);
				if ((look.state !== "done" || look.naming) && Date.now() - begun < times.giveUp) timer = setTimeout(next, times.again);
			})
			.catch(() => void 0);
	}, times.first);
	return () => {
		live = false;
		clearTimeout(timer);
	};
}

/** The warning before a run (owner, 22 December 2026): the first scans do not look like the chosen template. */
export type FormLookWords = {
	title: string;
	/** What was seen, and what happens when the run is started anyway. */
	text: string;
	/** What to do. */
	advice: string;
	/** The Template line of the Ready list. */
	ready: string;
	/** The one template these scans do look like (none, or more than one: named in `advice` only). */
	use: { id: string; name: string } | null;
};

const quoted = (names: string[], last: string) => {
	const all = names.map((name) => `“${name}”`);
	return all.length < 2 ? all.join("") : `${all.slice(0, -1).join(", ")} ${last} ${all[all.length - 1]}`;
};

/** "MBDL003, MBDL004 and 2 more"; the scans lying in the scans folder itself have no folder name. */
function folderNames(folders: string[]): string {
	const names = folders.map((name) => name || "the scanned sheets folder itself");
	const shown = names.length > 3 ? [...names.slice(0, 2), `${names.length - 2} more`] : names;
	return shown.length < 2 ? shown.join("") : `${shown.slice(0, -1).join(", ")} and ${shown[shown.length - 1]}`;
}

/** The words of the warning, or null when there is nothing to warn about (they fit, or nothing can be said). */
export function formLookWords(look: FormLook | null, templateName: string): FormLookWords | null {
	if (!look || look.state !== "done" || (look.verdict !== "other" && look.verdict !== "some")) return null;
	const looked = look.looked ?? 0;
	const errors = look.errors ?? 0;
	if (!looked || !errors) return null;
	const folders = look.verdict === "some" ? look.folders ?? [] : [];
	const all = errors === looked;
	const those = `the ${formatNumber(looked)} sheets looked at`;
	const marks = (look.noMarks ?? 0) * 2 > errors;  // the template's corner marks are not there at all
	const hardly = look.unsure ? `, and ${formatNumber(look.unsure)} more hardly ${look.unsure === 1 ? "does" : "do"}` : "";
	const seen = marks
		? `the corner marks of “${templateName}” were not found on ${looked === 1 ? "the sheet looked at" : all ? `any of ${those}` : `${formatNumber(errors)} of ${those}`}`
		: looked === 1 ? `the sheet looked at does not match “${templateName}”`
		: all ? `none of ${those} matches “${templateName}”`
		: `${formatNumber(errors)} of ${those} ${errors === 1 ? "does" : "do"} not match “${templateName}”${hardly}`;
	const inside = folders.length ? `In ${folderNames(folders)}, ` : "";
	const sentence = `${inside}${inside ? seen : seen.charAt(0).toUpperCase() + seen.slice(1)}.`;
	const where = folders.length ? ` in ${folders.length === 1 ? "this folder" : "these folders"}` : "";
	// Fewer than 4 of 5 are errors: the others would be read, with another form's print taken for answers.
	const happens = errors >= 0.8 * looked
		? `nearly all sheets${where} become errors, with no answers in the result files`
		: `many sheets${where} become errors, with no answers in the result files, and others may get wrong answers`;
	const named = look.verdict === "other" ? look.named ?? [] : [];
	return {
		title: folders.length ? "Some of these scans do not look like this template" : "These scans do not look like this template",
		text: `${sentence} If you start anyway, ${happens}.`,
		advice: folders.length
			? `Check ${folders.length === 1 ? "this folder, or process it on its own with its" : "these folders, or process them on their own with their"} own template.`
			: `${named.length ? `They look like sheets of ${quoted(named.map((item) => item.name), "or")}. ` : ""}Choose another template, or check that this is the right folder.`,
		ready: folders.length ? `${templateName}: some of these scans do not look like it` : `${templateName}: these scans do not look like it`,
		use: named.length === 1 ? named[0] : null,
	};
}
