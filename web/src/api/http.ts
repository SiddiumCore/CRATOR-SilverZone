/**
 * The local agent's address. Always http://127.0.0.1:5757 in normal use; for
 * development and parallel testing `?agent=<port>` in the page URL points the
 * UI at an agent on another port of this computer (loopback only).
 */
function agentBase(): string {
	try {
		const requested = new URLSearchParams(window.location.search).get("agent");
		if (requested && /^\d{2,5}$/.test(requested)) return `http://127.0.0.1:${requested}`;
	} catch {
		/* no window (tests) */
	}
	return "http://127.0.0.1:5757";
}

export const BASE = agentBase();

export class ApiError extends Error {
	status: number;
	code?: string;
	details: Record<string, unknown>;
	constructor(message: string, status: number, code?: string, details: Record<string, unknown> = {}) {
		super(message);
		this.status = status;
		this.code = code;
		this.details = details;
	}
}

export async function parseError(response: Response, fallback: string): Promise<ApiError> {
	let detail = fallback;
	let code: string | undefined;
	let details: Record<string, unknown> = {};
	try {
		const body = await response.json();
		if (body && typeof body.code === "string" && typeof body.message === "string") {
			detail = body.message;
			code = body.code;
			details = body;
			if (body.code.startsWith("licence_")) window.dispatchEvent(new CustomEvent("crator-licence-blocked", { detail }));
		} else if (body && typeof body.detail === "string") detail = body.detail;
		else if (body && Array.isArray(body.detail) && body.detail[0]?.msg) detail = body.detail[0].msg;
	} catch {
		/* non-JSON error body */
	}
	return new ApiError(detail, response.status, code, details);
}

export function isLicenceBlocked(error: unknown): boolean {
	return error instanceof ApiError && !!error.code?.startsWith("licence_");
}

export async function getJson<T>(path: string, params?: Record<string, string | number | boolean | undefined | null>): Promise<T> {
	const query = params
		? "?" +
			new URLSearchParams(
				Object.entries(params)
					.filter(([, value]) => value !== undefined && value !== null && value !== "")
					.map(([key, value]) => [key, String(value)]),
			).toString()
		: "";
	const response = await fetch(`${BASE}${path}${query}`);
	if (!response.ok) throw await parseError(response, `Request failed (${response.status})`);
	return response.json() as Promise<T>;
}

export async function sendJson<T>(path: string, body: unknown, method: "POST" | "PUT" | "DELETE" = "POST"): Promise<T> {
	const response = await fetch(`${BASE}${path}`, {
		method,
		headers: { "Content-Type": "application/json" },
		body: body === undefined ? undefined : JSON.stringify(body),
	});
	if (!response.ok) throw await parseError(response, `Request failed (${response.status})`);
	return response.json() as Promise<T>;
}

export async function sendForm<T>(path: string, form: FormData): Promise<T> {
	const response = await fetch(`${BASE}${path}`, { method: "POST", body: form });
	if (!response.ok) throw await parseError(response, `Request failed (${response.status})`);
	return response.json() as Promise<T>;
}

export async function deleteJson<T>(path: string): Promise<T> {
	const response = await fetch(`${BASE}${path}`, { method: "DELETE" });
	if (!response.ok) throw await parseError(response, `Request failed (${response.status})`);
	return response.json() as Promise<T>;
}

export function url(path: string, params?: Record<string, string | number | undefined>): string {
	const query = params
		? "?" + new URLSearchParams(Object.entries(params).filter(([, v]) => v !== undefined).map(([k, v]) => [k, String(v)])).toString()
		: "";
	return `${BASE}${path}${query}`;
}

export function errorMessage(error: unknown, fallback = "Something went wrong."): string {
	if (error instanceof Error && error.message) return error.message;
	return fallback;
}
