/** What a handwriting value may contain (src/generic/handwriting_local charsets; fields.LOCAL_TEXT_CHARSETS). */
export const TEXT_KINDS = [
	{ value: "name", label: "Name (letters)" },
	{ value: "mobile", label: "Mobile number" },
	{ value: "digits", label: "Number (digits)" },
	{ value: "email", label: "E-mail address" },
	{ value: "alnum", label: "Letters and digits (username, code)" },
	{ value: "text", label: "Any text" },
];

/**
 * Kinds with a form a reading can be checked against (``check``; src/generic/value_checks.py): the
 * label of the check box, and what it flags. A mobile number has 10 digits, or 12 with 91 in front.
 */
export const CHECKED_KINDS: Record<string, { label: string; help: string }> = {
	email: {
		label: "Flag a value that is not an e-mail address",
		help: "A reading without a name, @ and a domain such as gmail.com (part of the address written outside the box) is flagged, and sent to AI when unsure sheets go to AI. A blank box, a dash or NA is not flagged.",
	},
	mobile: {
		label: "Flag a value that is not a mobile number",
		help: "A mobile number has 10 digits starting 6-9, or 12 with 91 in front (+91 too). Any other reading is flagged, and sent to AI when unsure sheets go to AI. A blank box, a dash or NA is not flagged.",
	},
};

export function hasForm(kind: string | undefined): boolean {
	return Boolean(kind && CHECKED_KINDS[kind]);
}

/**
 * The patch for choosing a kind of text: a kind with a form brings its check with it (owner, 8 November
 * 2026: "when the user selects it, the format check comes with it"); one without drops it.
 */
export function kindPatch(kind: string): { charset: string; check: true | undefined } {
	return { charset: kind, check: hasForm(kind) ? true : undefined };
}

/** A sensible text kind from a zone's name ("Mobile_No" -> mobile, "Email" -> email, "Roll_No" -> digits). */
export function guessTextKind(name: string): string {
	if (/mail/i.test(name)) return "email";
	if (/(mobile|phone|whats.?app.?(no|num)|contact.?(no|num))/i.test(name)) return "mobile";
	if (/(number|\bno\b|pin|zip|roll|digits)/i.test(name)) return "digits";
	if (/user|whatsapp|handle|code|\bid\b/i.test(name)) return "alnum";
	if (/name/i.test(name)) return "name";
	return "text";
}
