import { useEffect, useRef, useState } from "react";
import { ArrowClockwise, FolderOpen } from "@phosphor-icons/react";
import { errorMessage } from "../api/http";
import { pickFolder } from "../api/platform";
import { getScanMoves, moveScansAgain, openMovedScans, type ScanMoves, type ScanPlan } from "../api/scanMoves";
import { sayFolderWindowOpen } from "../lib/folderWindow";
import { plural } from "../lib/handwriting";
import { formatNumber, useApp, usePolling } from "../lib/store";
import { Button, Field, Notice, Panel, PathPicker, ProgressBar, Switch } from "../ui";

/**
 * The scans read go to Processed_files, the sheets CRATOR could not read to Error_files, when the batch is done
 * (SilverZone; owner, 14 November 2026). The switch and the two folders on the Process page; what happened on the
 * finished panel and on Results (with Try again / Move now).
 */

const ACTIVE = new Set(["waiting", "moving"]);

/** The Process page's switch and folders (shown when the sheets are read). */
export function ScanMovesField({ plan, disabled }: { plan: ScanPlan | null; disabled: boolean }) {
	const { prefs, setPrefs, toast } = useApp();
	const choose = async (which: "processedDir" | "errorDir") => {
		try {
			const picked = await pickFolder(which === "processedDir" ? "Choose where the sheets read go" : "Choose where the sheets not read go");
			setPrefs(which === "processedDir" ? { processedDir: picked.path } : { errorDir: picked.path });
		} catch (error) {
			if (sayFolderWindowOpen(error, toast)) return;
			const message = errorMessage(error);
			if (!message.includes("No folder")) toast("error", "Folder picker failed", message);
		}
	};
	if (plan?.movesOff) {
		return <p className="field-help">{plan.movesOff}</p>;
	}
	return (
		<div className="col gap-3">
			<Switch
				checked={prefs.moveScans}
				onChange={(on) => setPrefs({ moveScans: on })}
				disabled={disabled}
				label="Move the scans out when the batch is done"
				description="Sheets read go to Processed_files. Sheets that could not be read (corner marks not found, sheet not straight, picture unreadable) go to Error_files. Each keeps its folder. A sheet without a barcode counts as read."
			/>
			{prefs.moveScans && (
				<>
					<Field label="Processed_files folder">
						<PathPicker value={prefs.processedDir} placeholder="In the scanned sheets folder" onPick={() => void choose("processedDir")} onClear={prefs.processedDir ? () => setPrefs({ processedDir: null }) : undefined} disabled={disabled} />
					</Field>
					<Field label="Error_files folder" help="CRATOR remembers these folders. The result files keep showing where each sheet was scanned.">
						<PathPicker value={prefs.errorDir} placeholder="In the scanned sheets folder" onPick={() => void choose("errorDir")} onClear={prefs.errorDir ? () => setPrefs({ errorDir: null }) : undefined} disabled={disabled} />
					</Field>
					{plan?.moveProblem && <Notice tone="warning" title="Choose other folders">{plan.moveProblem}</Notice>}
				</>
			)}
			{plan?.scansBusy && <Notice tone="warning">{plan.scansBusy}</Notice>}
			{plan?.scansLeft && <Notice tone="warning">{plan.scansLeft}</Notice>}
		</div>
	);
}

/** Why the scans of a finished move stay where they were, in one line ("12 open in another program, 2 changed ..."). */
function leftReasons(moves: ScanMoves): string {
	const reasons = Object.entries(moves.keptReasons ?? {}).filter(([, count]) => count > 0);
	return reasons.map(([reason, count]) => `${formatNumber(count)} ${reason}`).join(", ");
}

/** What happened to the scans of a batch: progress, where they went, what stayed and why (``panel``: in a panel of
 * its own, shown only when there is something to say; ``offerMove``: a batch never moved offers Move now;
 * ``onSettled``: called once a move has ended, so the page can look at the scans folder again). The finished panel
 * asks for a few seconds while no move is there yet: the run's last act asks for it just after the run ends. */
export function ScanMovesStatus({ dir, offerMove = false, panel = false, problemsOnly = false, onSettled }: { dir: string; offerMove?: boolean; panel?: boolean; problemsOnly?: boolean; onSettled?: () => void }) {
	// ``problemsOnly`` (the Process screen, whose run panel shows the move itself, ADR-067): only what needs doing.
	const body = useScanMovesBody(dir, offerMove, panel, onSettled, problemsOnly);
	if (!body) return null;
	return panel ? <Panel title="Scans after reading">{body}</Panel> : body;
}

function useScanMovesBody(dir: string, offerMove: boolean, waitForStart: boolean, onSettled?: () => void, problemsOnly = false): JSX.Element | null {
	const { toast, prefs } = useApp();
	const [moves, setMoves] = useState<ScanMoves | null>(null);
	const [canMove, setCanMove] = useState(false);
	const [movedWith, setMovedWith] = useState<string | null>(null);
	const [noMove, setNoMove] = useState<string | null>(null);
	const [loaded, setLoaded] = useState(false);
	const [asking, setAsking] = useState(false);
	const [misses, setMisses] = useState(0);
	const load = async () => {
		try {
			const answer = await getScanMoves(dir);
			setMoves(answer.moves);
			if (!answer.moves) setMisses((count) => count + 1);
			setCanMove(Boolean(answer.canMove));
			setMovedWith(answer.movedWith ?? null);
			setNoMove(answer.noMove ?? null);
		} catch {
			/* an older agent, or the batch is gone: nothing to show */
		} finally {
			setLoaded(true);
		}
	};
	useEffect(() => {
		setMoves(null);
		setLoaded(false);
		setMisses(0);
		void load();
	}, [dir]); // eslint-disable-line react-hooks/exhaustive-deps
	const active = Boolean(moves && (ACTIVE.has(moves.state) || moves.running));
	// Not read just now (another program has the move's record open): said, and looked at again; nothing is settled.
	const unread = moves?.state === "unread";
	usePolling(load, 1000, active || unread || (waitForStart && !moves && misses < 15));
	const settled = useRef("");
	useEffect(() => {
		if (!moves || active || unread) return;
		const mark = `${dir}|${moves.finished ?? moves.state}`;
		if (settled.current === mark) return;
		settled.current = mark;
		onSettled?.();
	}, [moves, active]); // eslint-disable-line react-hooks/exhaustive-deps
	const again = async () => {
		setAsking(true);
		try {
			// Try again keeps the batch's own folders; Move now uses the folders chosen on the Process screen.
			const answer = await moveScansAgain(dir, moves ? {} : { processedDir: prefs.processedDir, errorDir: prefs.errorDir });
			setMoves(answer.moves);
		} catch (error) {
			toast("error", "The scans could not be moved", errorMessage(error));
		} finally {
			setAsking(false);
		}
	};
	const open = (which: "processed" | "errors" | "list") =>
		void openMovedScans(dir, which).catch((error) => toast("error", "Could not open the folder", errorMessage(error)));
	if (!loaded) return null;
	if (!moves) {
		if (movedWith && offerMove) return <p className="small muted">{movedWith}</p>;
		if (noMove && offerMove) return <p className="small muted">{noMove}</p>;
		if (!canMove || !offerMove) return null;
		return (
			<p className="small muted row wrap gap-2">
				The scans of this batch are still in the scanned sheets folder.
				<Button size="sm" variant="ghost" icon={<ArrowClockwise size={14} />} onClick={() => void again()} loading={asking}>Move now</Button>
			</p>
		);
	}
	const moved = (moves.moved?.processed ?? 0) + (moves.moved?.errors ?? 0);
	const total = moves.total ?? 0;
	if (problemsOnly && (active || (moves.state === "done" && !(moves.left ?? 0)))) return null;
	if (active) {
		return (
			<div className="col gap-2">
				<ProgressBar value={moved} max={Math.max(1, total)} indeterminate={!total} label="Moving the scans" />
				<p className="small secondary-text">
					{moves.state === "waiting" && !moved ? "The scans are moved when the JPG copies are made." : total ? `Moving the scans: ${formatNumber(moved)} of ${formatNumber(total)}` : "Moving the scans"}
				</p>
			</div>
		);
	}
	const tryAgain = <Button size="sm" icon={<ArrowClockwise size={14} />} onClick={() => void again()} loading={asking}>Try again</Button>;
	if (moves.state === "off" || unread) return <Notice tone="info">{moves.message}</Notice>;
	if (moves.state === "failed" || moves.state === "stopped") {
		return <Notice tone="warning" title="Not every scan was moved" action={tryAgain}>{moves.message} {moved ? `${formatNumber(moved)} of ${formatNumber(total)} were moved.` : ""}</Notice>;
	}
	const left = moves.left ?? 0;
	const other = moves.otherFiles?.moved ?? 0;
	// Try again only for scans it may still move (open in another program, no permission ...); a link, a path too long
	// or a scan changed since stays for good, and is said once here.
	const retryable = moves.retryable ?? left;
	return (
		<div className="col gap-2">
			<Notice
				tone="success"
				action={
					<span className="row gap-2">
						{(moves.moved?.processed ?? 0) > 0 && <Button size="sm" icon={<FolderOpen size={14} />} onClick={() => open("processed")}>Processed_files</Button>}
						{(moves.moved?.errors ?? 0) > 0 && <Button size="sm" icon={<FolderOpen size={14} />} onClick={() => open("errors")}>Error_files</Button>}
						{moves.listFile && <Button size="sm" variant="ghost" onClick={() => open("list")}>List</Button>}
					</span>
				}
			>
				{plural(moved, "scan")} moved: {formatNumber(moves.moved?.processed ?? 0)} to Processed_files, {formatNumber(moves.moved?.errors ?? 0)} to Error_files.
				{other ? ` ${plural(other, "other file")} went with ${other === 1 ? "its" : "their"} folder${other === 1 ? "" : "s"}.` : ""}
				{moves.renamed ? ` ${plural(moves.renamed, "file")} got a number (“name (2)”): the name was taken there.` : ""}
			</Notice>
			{left > 0 && (
				<Notice tone="warning" title={`${plural(left, "scan")} stayed in the scanned sheets folder`} action={retryable > 0 ? tryAgain : undefined}>
					{leftReasons(moves)}.
				</Notice>
			)}
		</div>
	);
}
