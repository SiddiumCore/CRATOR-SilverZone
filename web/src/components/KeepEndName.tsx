/**
 * A results folder name that keeps its end visible when space runs out.
 *
 * "New dated folder for each run" names a folder "<scans folder> YYYY-MM-DD HH.MM"
 * (" (2)" for a second run in the same minute; src/generic/run_folders.py): the date and
 * time tell runs apart, so they always stay and the scans-folder part is shortened with
 * "…". Any other name is shortened at its end as before. The full name is the tooltip.
 */
const DATED_END = / \d{4}-\d{2}-\d{2} \d{2}\.\d{2}(?: \(\d+\))?$/;

export function KeepEndName({ name, className = "" }: { name: string; className?: string }) {
	const match = DATED_END.exec(name);
	if (!match || match.index === 0) {
		return (
			<span className={`truncate ${className}`} title={name}>
				{name}
			</span>
		);
	}
	return (
		<span className={`keep-end ${className}`} title={name}>
			<span className="keep-end-head">{name.slice(0, match.index)}</span>
			<span className="keep-end-tail">{match[0]}</span>
		</span>
	);
}
