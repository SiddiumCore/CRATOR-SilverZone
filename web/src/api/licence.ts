import { getJson, sendJson, BASE, parseError } from "./http";

export type LicenceStatus = {
	state: "dev" | "checking" | "unlicensed" | "demo" | "licensed" | "readonly";
	reason: string | null;
	enforced: boolean;
	type: "demo" | "paid" | null;
	licensee: string | null;
	keyHint: string | null;
	seats: number | null;
	pcsUsed: number | null;
	movesLeft: number | null;
	offline: boolean;
	leaseExpires: number | null;
	renewDue: number | null;
	validUntil: number | null;
	updatesUntil: number | null;
	demo: { endsAt: number; scansLeft: number; vm: boolean } | null;
	features: Record<string, boolean>;
	installId: string | null;
	checkedAt: number;
	siteBase: string | null;
	termsRequired?: boolean;
	institution?: string;
};
export type OfflineRequest = { available: boolean; url: string | null };
export const getLicence = () => getJson<LicenceStatus>("/api/licence");
export type TermsAcceptance = { version: string; privacyVersion: string; acceptedAt: number; institution: string };
export const activateLicence = (key: string, move: boolean, terms: TermsAcceptance) =>
    sendJson<LicenceStatus>("/api/licence/activate", { key, move, terms });
export const acceptTerms = (terms: TermsAcceptance) => sendJson<LicenceStatus>("/api/licence/terms", terms);
export const deactivateLicence = () => sendJson<LicenceStatus>("/api/licence/deactivate", {});
export const refreshLicence = () => sendJson<LicenceStatus>("/api/licence/refresh", {});
export const offlineRequest = (key: string | undefined, terms: TermsAcceptance) =>
    sendJson<OfflineRequest>("/api/licence/offline-request", { key, terms });
export async function loadLicenceFile(file: File) {
	const response = await fetch(`${BASE}/api/licence/file`, { method: "POST", headers: { "Content-Type": "application/json" }, body: file });
	if (!response.ok) throw await parseError(response, "The licence file could not be loaded. Try again.");
	return response.json() as Promise<LicenceStatus>;
}

export const startDemo = (terms: TermsAcceptance) => sendJson<LicenceStatus>("/api/licence/demo/start", { terms });
