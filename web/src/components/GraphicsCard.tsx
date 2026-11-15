/**
 * Settings > Processing defaults > This computer's graphics card (ADR-059 item 36), under the switch "Read handwriting
 * on the graphics card": which graphics card CRATOR found, whether it can read handwriting on it, why not when it
 * cannot and what to do, and Check now (the real check, about a minute; again after a driver update). The words are
 * the agent's (src/generic/hw_check.py). The last check's driver words (``checked.detail``) are never shown.
 */
import { useEffect, useRef, useState } from "react";
import { getGraphicsCard, startGraphicsCheck, type GraphicsAdapter, type GraphicsCardState, type GraphicsCheckResult, type GraphicsStatus } from "../api/graphicsCard";
import { errorMessage } from "../api/http";
import { waitForJob, type Job } from "../api/platform";
import { Button, Notice } from "../ui";

const READING_NOW = "CRATOR is reading sheets on this computer: check the graphics card after that reading ends.";

/** The colour of a status: green when the card reads faster, red when it could not be used, amber when slower or none. */
export function statusTone(status: GraphicsStatus): "success" | "error" | "warning" | "info" {
	if (status === "ready") return "success";
	if (status === "failed") return "error";
	if (status === "slower" || status === "none") return "warning";
	return "info";
}

/** One adapter Windows lists: its memory and driver, and why Automatic uses it or not. */
export function adapterLine(adapter: GraphicsAdapter): string {
	const facts: string[] = [];
	if (adapter.memoryBytes > 0) facts.push(`${adapter.memory} of its own memory`);
	if (adapter.driverVersion) {
		const nvidia = adapter.nvidiaVersion ? ` (NVIDIA ${adapter.nvidiaVersion})` : "";
		const date = adapter.driverDate ? ` of ${adapter.driverDate}` : "";
		facts.push(`driver ${adapter.driverVersion}${nvidia}${date}`);
	}
	const head = facts.length ? `${adapter.name}: ${facts.join(", ")}.` : `${adapter.name}.`;
	return adapter.note ? `${head} ${adapter.note.charAt(0).toUpperCase()}${adapter.note.slice(1)}.` : head;
}

export function GraphicsCardView({ state, job, error, choice, onCheck }: { state: GraphicsCardState | null; job: Job | null; error: string; choice: "auto" | "off"; onCheck: () => void }) {
	if (!state) {
		return (
			<div className="col gap-2">
				<span className="field-label">This computer's graphics card</span>
				<div className="skeleton" style={{ height: 48 }} />
				{error && <div className="field-error">{error}</div>}
			</div>
		);
	}
	const checking = !!job && (job.state === "running" || job.state === "queued");
	const open = state.status === "failed" || state.status === "none";
	return (
		<div className="col gap-2" data-status={state.status}>
			<div className="row between wrap gap-3">
				<span className="field-label">This computer's graphics card</span>
				<Button size="sm" onClick={onCheck} loading={checking} disabled={state.reading}>
					{checking ? "Checking…" : "Check now"}
				</Button>
			</div>
			<Notice tone={statusTone(state.status)}>{state.summary}</Notice>
			{checking && (
				<p className="small secondary-text">
					{job?.message || "Checking the graphics card"}. The check takes about a minute; the card and the processor read the same test sheets.
				</p>
			)}
			{state.reading && !checking && <p className="xsmall muted">{READING_NOW}</p>}
			{choice === "off" && <p className="xsmall muted">Set to Off above: runs read handwriting on the processor. Check now still tests the card.</p>}
			{state.todo && !checking && <p className="small text-pretty">{state.todo}</p>}
			{error && <div className="field-error">{error}</div>}
			{(state.adapters.length > 0 || state.details.length > 0) && (
				<details open={open}>
					<summary className="small">What CRATOR found</summary>
					<ul className="small secondary-text col gap-1" style={{ margin: "6px 0 0", paddingLeft: 18 }}>
						{state.details.map((line, index) => (
							<li key={`d${index}`}>{line}</li>
						))}
						{state.adapters.map((adapter, index) => (
							<li key={`a${index}`}>{adapterLine(adapter)}</li>
						))}
					</ul>
				</details>
			)}
		</div>
	);
}

/** The panel with its data: loaded when Settings opens, a check under way followed, the result shown when it ends. */
export function GraphicsCardPanel({ choice }: { choice: "auto" | "off" }) {
	const [state, setState] = useState<GraphicsCardState | null>(null);
	const [job, setJob] = useState<Job | null>(null);
	const [error, setError] = useState("");
	const alive = useRef(true);

	/** `keepError`: after a check, what it said (stopped, could not run) stays on screen. */
	const load = async (keepError = false) => {
		try {
			const next = await getGraphicsCard();
			if (!alive.current) return;
			setState(next);
			if (!keepError) setError("");
			if (next.job && (next.job.state === "running" || next.job.state === "queued")) void follow(next.job);
		} catch (failure) {
			if (alive.current) setError(errorMessage(failure));
		}
	};

	const follow = async (started: Job) => {
		setJob(started);
		try {
			const done = await waitForJob(started.id, (update) => alive.current && setJob(update), 1000);
			if (!alive.current) return;
			const result = done.result as GraphicsCheckResult | null;
			if (done.state === "error") setError(done.error ?? "The check could not run.");
			else if (done.state === "cancelled" || (result && "stopped" in result)) setError(result && "summary" in result ? result.summary : "The check was stopped.");
		} catch (failure) {
			if (alive.current) setError(errorMessage(failure));
		} finally {
			if (alive.current) {
				setJob(null);
				await load(true);
			}
		}
	};

	useEffect(() => {
		alive.current = true;
		void load();
		return () => {
			alive.current = false;
		};
	}, []); // eslint-disable-line react-hooks/exhaustive-deps

	const check = async () => {
		setError("");
		try {
			const { job: started } = await startGraphicsCheck();
			await follow(started);
		} catch (failure) {
			setError(errorMessage(failure));
			void load(true);
		}
	};

	return <GraphicsCardView state={state} job={job} error={error} choice={choice} onCheck={() => void check()} />;
}
