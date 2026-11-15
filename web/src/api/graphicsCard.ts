/**
 * Settings > Processing defaults > This computer's graphics card (agent/graphics_card.py, ADR-059 item 36): what
 * CRATOR found, whether it can read handwriting on it, and "Check now". The words come from the agent
 * (src/generic/hw_check.py), so the screen and the Guide say the same thing.
 */
import { getJson, sendJson } from "./http";
import type { Job } from "./platform";

export type GraphicsStatus = "ready" | "same" | "slower" | "failed" | "busy" | "found" | "weak" | "none" | "not-installed";

export type GraphicsAdapter = {
	name: string;
	maker: string;
	memory: string;
	memoryBytes: number;
	driverVersion: string;
	driverDate: string;
	nvidiaVersion: string;
	used: boolean;
	note: string;
};

export type GraphicsCardState = {
	status: GraphicsStatus;
	summary: string;
	details: string[];
	todo: string;
	package: boolean;
	/** False on a Mac: the processor reads, nothing is listed or checked. */
	windows?: boolean;
	adapters: GraphicsAdapter[];
	card: { name: string; maker: string; memory: string; weak: boolean } | null;
	/** The last check's facts (kept for support; its ``detail`` holds the driver's own words and is never shown). */
	checked: Record<string, unknown> | null;
	job: Job | null;
	/** CRATOR reads sheets on this computer now: Check now is refused until that reading ends. */
	reading: boolean;
};

/** A finished check's result: the panel's state, or ``stopped`` when a reading started and stopped it. */
export type GraphicsCheckResult = GraphicsCardState | { stopped: true; summary: string };

export const getGraphicsCard = () => getJson<GraphicsCardState>("/api/graphics-card");
export const startGraphicsCheck = () => sendJson<{ job: Job }>("/api/graphics-card/check", {});
