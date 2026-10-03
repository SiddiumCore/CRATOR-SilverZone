import type { Icon } from "@phosphor-icons/react";
import {
	Barcode,
	CalendarBlank,
	CheckSquareOffset,
	GridNine,
	Hash,
	IdentificationCard,
	Image as ImageIcon,
	LineSegment,
	ListBullets,
	ListNumbers,
	NumberCircleNine,
	Password,
	PencilLine,
	QrCode,
	RadioButton,
	Rectangle,
	Signature,
	TextAa,
	TextT,
	UserSquare,
} from "@phosphor-icons/react";
import type { DesignElement, DesignSchema, ElementType } from "../api/design";
import { str } from "./model";

export type CatalogItem = { type: ElementType; label: string; hint: string; icon: Icon; key?: string };
export type CatalogGroup = { id: string; label: string; blurb: string; icon: Icon; items: CatalogItem[] };

export const CATALOG: CatalogGroup[] = [
	{
		id: "answers",
		label: "Answers",
		blurb: "Bubble blocks students fill in",
		icon: ListNumbers,
		items: [
			{ type: "mcq", label: "Multiple choice", hint: "Numbered questions with A–D bubbles", icon: ListNumbers, key: "m" },
			{ type: "truefalse", label: "True / False", hint: "Two options per question", icon: CheckSquareOffset, key: "f" },
			{ type: "integer", label: "Integer", hint: "One digit 0–9 per question", icon: NumberCircleNine },
			{ type: "matrix", label: "Matrix match", hint: "Rows matched to columns", icon: GridNine, key: "x" },
			{ type: "numeric", label: "Numeric answer", hint: "Signed decimals, digit by digit", icon: Hash, key: "u" },
		],
	},
	{
		id: "candidate",
		label: "Candidate",
		blurb: "Who filled the sheet",
		icon: IdentificationCard,
		items: [
			{ type: "id", label: "Roll number", hint: "Digit grid with write-in boxes", icon: IdentificationCard, key: "r" },
			{ type: "alpha", label: "Name grid", hint: "One letter per column", icon: TextAa, key: "n" },
			{ type: "date", label: "Date", hint: "Day, month and year grid", icon: CalendarBlank, key: "d" },
			{ type: "choice", label: "Choice", hint: "Pick one, e.g. gender or set", icon: RadioButton, key: "c" },
		],
	},
	{
		id: "codes",
		label: "Codes",
		blurb: "Machine-readable identifiers",
		icon: Barcode,
		items: [
			{ type: "barcode", label: "Barcode", hint: "Code 128, Code 39 or EAN-13", icon: Barcode, key: "b" },
			{ type: "qr", label: "QR code", hint: "From a column, serial or fixed text", icon: QrCode, key: "q" },
			{ type: "icr", label: "ICR boxes", hint: "Handwritten characters, read offline", icon: Password, key: "k" },
		],
	},
	{
		id: "writein",
		label: "Write-in",
		blurb: "Space for handwriting",
		icon: PencilLine,
		items: [
			{ type: "handwriting", label: "Handwriting", hint: "Free text, read by Gemini or offline", icon: PencilLine, key: "w" },
			{ type: "signature", label: "Signature", hint: "Signature box with caption", icon: Signature, key: "s" },
			{ type: "photo", label: "Photo", hint: "Passport-size photo box", icon: UserSquare, key: "p" },
		],
	},
	{
		id: "content",
		label: "Content",
		blurb: "Text, artwork and structure",
		icon: TextT,
		items: [
			{ type: "text", label: "Text", hint: "Headings and labels, with {placeholders}", icon: TextT, key: "t" },
			{ type: "instructions", label: "Instructions", hint: "Bulleted rules and a marking guide", icon: ListBullets, key: "i" },
			{ type: "image", label: "Logo / image", hint: "PNG, JPG or WEBP artwork", icon: ImageIcon, key: "g" },
			{ type: "line", label: "Line", hint: "Rule or divider", icon: LineSegment, key: "l" },
			{ type: "box", label: "Box", hint: "Panel behind other elements", icon: Rectangle, key: "o" },
		],
	},
];

export const CATALOG_ITEMS: Record<ElementType, CatalogItem> = Object.fromEntries(CATALOG.flatMap((group) => group.items.map((item) => [item.type, item]))) as Record<ElementType, CatalogItem>;

export const SHORTCUTS: Record<string, ElementType> = Object.fromEntries(
	CATALOG.flatMap((group) => group.items.filter((item) => item.key).map((item) => [item.key as string, item.type])),
);

export const DRAG_MIME = "application/x-crator-element";

export function typeLabel(type: ElementType): string {
	return CATALOG_ITEMS[type]?.label ?? type;
}

export function TypeIcon({ type, size = 16, weight }: { type: ElementType; size?: number; weight?: "regular" | "bold" | "fill" | "duotone" }) {
	const IconComponent = CATALOG_ITEMS[type]?.icon ?? Rectangle;
	return <IconComponent size={size} weight={weight} />;
}

/** Human name of an element for lists and headers. */
export function elementName(el: DesignElement, schema: DesignSchema | null): string {
	const title = (el.title ?? "").trim();
	if (el.type === "text") {
		const text = str(el, schema, "text").replace(/\s+/g, " ").trim();
		return text ? (text.length > 40 ? `${text.slice(0, 40)}…` : text) : "Text";
	}
	if (title) return title.length > 40 ? `${title.slice(0, 40)}…` : sentenceCase(title);
	if ((el.type === "signature" || el.type === "photo") && !el.capture) {
		const caption = str(el, schema, "caption").trim();
		if (caption) return caption.length > 40 ? `${caption.slice(0, 40)}…` : caption;
	}
	const name = typeof el.name === "string" ? el.name : "";
	if (name) return name;
	return typeLabel(el.type);
}

function sentenceCase(text: string): string {
	if (text !== text.toUpperCase()) return text;
	return text.charAt(0) + text.slice(1).toLowerCase();
}
