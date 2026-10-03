/** What an offline handwriting zone may contain (src/generic/handwriting_local charsets). */
export const TEXT_KINDS = [
	{ value: "name", label: "Name (letters)" },
	{ value: "digits", label: "Number or phone (digits)" },
	{ value: "email", label: "E-mail address" },
	{ value: "alnum", label: "Letters and digits (username, code)" },
	{ value: "text", label: "Any text" },
];

/** A sensible text kind from a zone's name ("Mobile_No" -> digits, "Email" -> email). */
export function guessTextKind(name: string): string {
	if (/mail/i.test(name)) return "email";
	if (/(mobile|phone|contact.?no|number|\bno\b|pin|zip|roll|digits)/i.test(name)) return "digits";
	if (/user|whatsapp|handle|code|\bid\b/i.test(name)) return "alnum";
	if (/name/i.test(name)) return "name";
	return "text";
}
