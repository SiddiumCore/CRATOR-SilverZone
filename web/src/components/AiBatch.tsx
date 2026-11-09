/**
 * A run's Google batch on the Results screen (owner, 9 November 2026): every sheet's boxes set to AI go to
 * Google at half price; the agent asks Google every 30 seconds while it reads (every 2 minutes after half an
 * hour; agent/ai_batches.py), and "Check now" asks
 * at once. The list shows one line per batch (`aiBatchLine`); the review screen a strip with the state and
 * its actions (`AiBatchStrip`). A batch can also be named (`RenameDialog`): the folder keeps its name.
 */
import { useEffect, useRef, useState } from "react";
import { Check, CloudArrowUp, X } from "@phosphor-icons/react";

import { cancelAiBatch, checkAiBatch, getAiBatch, setRunLabel, aiBatchActive, type AiBatch } from "../api/platform";
import { errorMessage } from "../api/http";
import { ago, aiBatchLine, batchProgress, batchSteps, inTime } from "../lib/aiBatch";
import { formatDate, formatNumber, useApp } from "../lib/store";
import { Button, Dialog, Field, IconButton, ProgressBar, useConfirm } from "../ui";

export { aiBatchLine, doneText } from "../lib/aiBatch";

/** The current time in seconds, updated every `ms` while `active`. */
export function useSecondsNow(active: boolean, ms = 15000): number {
	const [now, setNow] = useState(() => Date.now() / 1000);
	useEffect(() => {
		if (!active) return;
		const timer = window.setInterval(() => setNow(Date.now() / 1000), ms);
		return () => window.clearInterval(timer);
	}, [active, ms]);
	return now;
}

const DISMISSED_KEY = "crator-ai-batch-dismissed";

function dismissed(id: string): boolean {
	try {
		return (JSON.parse(window.localStorage.getItem(DISMISSED_KEY) || "[]") as string[]).includes(id);
	} catch {
		return false;
	}
}

function dismiss(id: string): void {
	try {
		const items = (JSON.parse(window.localStorage.getItem(DISMISSED_KEY) || "[]") as string[]).filter((item) => item !== id);
		window.localStorage.setItem(DISMISSED_KEY, JSON.stringify([...items.slice(-199), id]));
	} catch {
		/* a convenience only */
	}
}

/**
 * The review screen's strip for the run's Google batch: what it is doing, Check now, Cancel, Try again.
 * While the batch waits it asks the agent every few seconds; when it finishes, `onFinished` reloads the
 * screen (the readings and the result files changed). A finished batch's strip can be closed.
 */
export function AiBatchStrip({ dir, batch, onChange, onFinished, onPartIn }: { dir: string; batch: AiBatch; onChange: (batch: AiBatch | null) => void; onFinished: (batch: AiBatch) => void; onPartIn?: () => void }) {
	const { toast } = useApp();
	const confirm = useConfirm();
	const live = aiBatchActive(batch);
	const now = useSecondsNow(live, 5000);
	const [busy, setBusy] = useState(false);
	const [hidden, setHidden] = useState(() => dismissed(batch.id));
	const previous = useRef<AiBatch["state"]>(batch.state);
	const partsIn = useRef(batch.stages?.partsIn ?? 0);
	useEffect(() => {
		const now = batch.stages?.partsIn ?? 0;
		if (now > partsIn.current && aiBatchActive(batch)) onPartIn?.(); // AI's answers of a part are in: the rows show them
		partsIn.current = now;
	}, [batch.stages?.partsIn]); // eslint-disable-line react-hooks/exhaustive-deps

	useEffect(() => {
		if (!live) return;
		let cancelled = false;
		const timer = window.setInterval(() => {
			getAiBatch(dir)
				.then(({ batch: next }) => {
					if (!cancelled) onChange(next);
				})
				.catch(() => undefined);
		}, batch.checking || batch.state === "packing" || batch.state === "reading" || batch.state === "finishing" || batch.progress ? 1500 : 5000);
		return () => {
			cancelled = true;
			window.clearInterval(timer);
		};
	}, [dir, live, batch.checking, batch.state, Boolean(batch.progress)]); // eslint-disable-line react-hooks/exhaustive-deps

	useEffect(() => {
		const was = previous.current;
		previous.current = batch.state;
		if (["packing", "sending", "waiting", "reading", "finishing", "error"].includes(was) && !aiBatchActive(batch)) onFinished(batch);
	}, [batch.state]); // eslint-disable-line react-hooks/exhaustive-deps

	if (!live && hidden) return null;

	const checkNow = async () => {
		setBusy(true);
		try {
			const answer = await checkAiBatch(dir);
			if (answer.batch) onChange(answer.batch);
		} catch (error) {
			toast("error", "Could not check now", errorMessage(error));
		} finally {
			setBusy(false);
		}
	};
	const cancel = async () => {
		const ok = await confirm({
			title: "Cancel the AI batch?",
			body: "Google stops reading this batch. Sheets it has not answered keep their offline readings, nothing is read at the full price, and the result files are written with what there is. You can send the batch again later.",
			confirmLabel: "Cancel the batch",
			cancelLabel: "Keep waiting",
			danger: true,
		});
		if (!ok) return;
		setBusy(true);
		try {
			onChange((await cancelAiBatch(dir)).batch);
		} catch (error) {
			toast("error", "Could not cancel the AI batch", errorMessage(error));
		} finally {
			setBusy(false);
		}
	};

	const line = aiBatchLine(batch, now);
	let text = line.detail;
	const progress = batchProgress(batch);
	let title = line.text;
	if (batch.progress?.what === "send" || batch.progress?.what === "upload") {
		const flight = batch.progress;
		const megabytes = (bytes: number) => formatNumber(bytes / (1024 * 1024), bytes < 10 * 1024 * 1024 ? 1 : 0);
		const starting = flight.starting ? `; starting ${formatNumber(flight.starting)} at Google` : "";
		title = "Sending to Google";
		text = `Uploading ${flight.uploading ? `${formatNumber(flight.uploading)} part${flight.uploading === 1 ? "" : "s"} ` : ""}(${megabytes(flight.done)} of ${megabytes(flight.total)} MB)${starting}. Each part starts at Google as soon as it is up.`;
	} else if (batch.state === "sending" && !batch.full) {
		title = "Sending to Google";
	}
	if (batch.progress?.what === "now") {
		text = `Reading ${formatNumber(batch.progress.done)} of ${formatNumber(batch.progress.total)} sheets Google did not answer, now (full price).`;
	}
	if (batch.state === "waiting") {
		title = "Waiting for Google";
		text = `Google is reading at half price${batch.sent ? ` (sent ${formatDate(batch.sent)})` : ""}. Last checked ${ago(batch.lastChecked, now)}, next check ${inTime(batch.nextCheck, now)}: CRATOR asks every 30 seconds while Google is reading, then every 2 minutes. Answers are laid over the readings as each part comes in; the result files are written when all are in.`;
	}
	const warnings = batch.warnings.length ? ` ${batch.warnings.join(" ")}` : "";
	const steps = live || batch.state === "done" ? batchSteps(batch) : [];

	return (
		<div className={`hw-strip ai-batch-strip ${line.tone}`} role="status" aria-live="polite">
			<CloudArrowUp size={15} weight="fill" aria-hidden />
			<span className="grow col gap-1">
				<span>
					<strong>{title}.</strong> {text}
					{!live && warnings}
					{batch.cancelRequested && live && " Cancelling…"}
				</span>
				{steps.length > 0 && (
					<ol className="ai-steps" aria-label="Where the batch is">
						{steps.map((step) => (
							<li key={step.name} className={step.state}>
								{step.state === "done" ? <Check size={11} weight="bold" aria-hidden /> : <span className="dot" aria-hidden />}
								<span>{step.name}</span>
								{step.count && <span className="count">{step.count}</span>}
							</li>
						))}
					</ol>
				)}
				{progress && live && <ProgressBar value={progress.value} max={progress.max} thin label={progress.label} />}
			</span>
			{live && batch.state !== "packing" && !batch.cancelRequested && (
				<Button size="sm" onClick={() => void checkNow()} loading={busy || batch.checking} data-tip={batch.state === "error" ? "Try again" : "Check now"} data-tip-desc="Asks Google about this batch now, instead of at the next check (every 30 seconds while Google reads (every 2 minutes after half an hour)).">
					{batch.state === "error" ? "Try again" : "Check now"}
				</Button>
			)}
			{live && !batch.cancelRequested && (
				<Button size="sm" variant="ghost" onClick={() => void cancel()} disabled={busy}>
					Cancel
				</Button>
			)}
			{!live && (
				<IconButton label="Close" size="sm" onClick={() => (dismiss(batch.id), setHidden(true))}>
					<X size={14} />
				</IconButton>
			)}
		</div>
	);
}

/** Name a batch on the Results screen (stored with the batch; the folder and files keep their names). */
export function RenameDialog({ dir, current, folder, onClose, onSaved }: { dir: string | null; current: string; folder: string; onClose: () => void; onSaved: (label: string) => void }) {
	const { toast } = useApp();
	const [value, setValue] = useState(current);
	const [saving, setSaving] = useState(false);
	useEffect(() => setValue(current), [current, dir]);
	const save = async () => {
		if (!dir) return;
		setSaving(true);
		try {
			const answer = await setRunLabel(dir, value);
			onSaved(answer.label);
			onClose();
		} catch (error) {
			toast("error", "Could not save the name", errorMessage(error));
		} finally {
			setSaving(false);
		}
	};
	return (
		<Dialog
			open={dir !== null}
			onClose={onClose}
			title="Name this batch"
			description={`Shown on the Results screen. The folder (${folder}) and the result files keep their names.`}
			footer={
				<>
					<Button onClick={onClose}>Cancel</Button>
					<Button variant="primary" onClick={() => void save()} loading={saving}>
						Save
					</Button>
				</>
			}
		>
			<Field label="Name" htmlFor="batch-label" help="Leave it empty to show the folder's name.">
				<input
					id="batch-label"
					className="input"
					value={value}
					maxLength={120}
					autoFocus
					placeholder={folder}
					onChange={(event) => setValue(event.target.value)}
					onKeyDown={(event) => {
						if (event.key === "Enter") void save();
					}}
				/>
			</Field>
		</Dialog>
	);
}
