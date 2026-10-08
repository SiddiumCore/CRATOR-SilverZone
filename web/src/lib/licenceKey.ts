const ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ";

export function keyBody(raw: string): string {
	return raw.toUpperCase().replace(/[\s-]+/g, "").replace(/^CRTR/, "").replace(/O/g, "0").replace(/[IL]/g, "1");
}

export function formatLicenceKey(raw: string): string {
	const compact = raw.toUpperCase().replace(/[\s-]+/g, "");
	// Let someone type the printed CRTR prefix without inserting it twice.
	if (compact.length > 0 && compact.length < 4 && "CRTR".startsWith(compact)) return compact;
	const value = keyBody(raw);
	return value ? "CRTR-" + (value.match(/.{1,5}/g) ?? []).join("-") : compact === "CRTR" ? "CRTR-" : "";
}

export async function validLicenceKey(raw: string): Promise<boolean> {
	const value = keyBody(raw);
	if (value.length !== 20 || [...value].some((c) => !ALPHABET.includes(c))) return false;
	const hash = new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(value.slice(0, 19))));
	return value[19] === ALPHABET[hash[0] & 31];
}
