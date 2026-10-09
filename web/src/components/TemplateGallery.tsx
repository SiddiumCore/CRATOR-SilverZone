import { ReactNode, useMemo, useRef, useState } from "react";
import { Barcode, Check, ListNumbers, LockSimple, MagnifyingGlass, MagnifyingGlassPlus, Password, PenNib, PencilLine, Play, QrCode, SealCheck, Signature, SquaresFour, Warning } from "@phosphor-icons/react";
import { referenceUrl, thumbnailUrl, type TemplateSummary } from "../api/platform";
import { plural } from "../lib/handwriting";
import { navigate } from "../lib/router";
import { useApp } from "../lib/store";
import { Button, Dialog, EmptyState } from "../ui";
import { ImageLightbox } from "./ImageLightbox";

type TemplateFact = { key: string; label: string; icon: ReactNode };

/** What a template reads, one item per kind: questions, barcodes, QR codes, ICR boxes, handwriting boxes (else its field count). */
export function templateFactList(template: TemplateSummary): TemplateFact[] {
	const facts: TemplateFact[] = [];
	const zones = template.zones ?? ({} as TemplateSummary["zones"]);
	if (template.questions) facts.push({ key: "questions", label: plural(template.questions, "question"), icon: <ListNumbers size={12} /> });
	if (zones.barcode) facts.push({ key: "barcode", label: plural(zones.barcode, "barcode"), icon: <Barcode size={12} /> });
	if (zones.qr) facts.push({ key: "qr", label: plural(zones.qr, "QR code"), icon: <QrCode size={12} /> });
	// ICR: the character boxes (an older agent only counts the zones).
	if (zones.icr) facts.push({ key: "icr", label: template.icrBoxes ? plural(template.icrBoxes, "ICR box", "ICR boxes") : `${zones.icr} ICR`, icon: <Password size={12} /> });
	if (zones.handwriting) facts.push({ key: "handwriting", label: plural(zones.handwriting, "handwriting box", "handwriting boxes"), icon: <PencilLine size={12} /> });
	if (!facts.length) facts.push({ key: "fields", label: plural(template.fields ?? 0, "field"), icon: <SquaresFour size={12} /> });
	return facts;
}

export function templateFacts(template: TemplateSummary): string {
	return templateFactList(template)
		.map((fact) => fact.label)
		.join(" · ");
}

/** The facts on one line; a fact never breaks inside ("1 handwriting box" wraps as a whole). */
function TemplateFactsText({ template }: { template: TemplateSummary }) {
	return (
		<>
			{templateFactList(template).map((fact, index) => (
				<span key={fact.key}>
					{index > 0 && " · "}
					<span style={{ whiteSpace: "nowrap" }}>{fact.label}</span>
				</span>
			))}
		</>
	);
}

/** The template's facts as small chips (the Process screen's template panel). */
export function TemplateFactChips({ template }: { template: TemplateSummary }) {
	return (
		<ul className="fact-chips" aria-label="What this template reads">
			{templateFactList(template).map((fact) => (
				<li key={fact.key} className="badge">
					{fact.icon}
					{fact.label}
				</li>
			))}
		</ul>
	);
}

const SOURCE_LABEL: Record<string, string> = { designer: "Designed", drawer: "Drawn", legacy: "Imported" };

/** Elements inside a card that handle their own clicks (menu, zoom, links). */
const OWN_CONTROLS = "button, a, input, select, textarea, label, [role='menu']";

function TemplateBadges({ template }: { template: TemplateSummary }) {
	const zones = template.zones ?? ({} as TemplateSummary["zones"]);
	return (
		<>
			{template.locked && <span className="badge" title="Protected: opens only on this PC" aria-label="Protected: opens only on this PC">
				<LockSimple size={12} />
			</span>}
			{template.builtin ? (
				<span className="badge outline">
					<SealCheck size={12} /> Built-in
				</span>
			) : (
				<span className="badge outline">{SOURCE_LABEL[template.source] ?? "Custom"}</span>
			)}
			{zones.barcode ? (
				<span className="badge" title="Barcode zones">
					<Barcode size={12} />
				</span>
			) : null}
			{zones.qr ? (
				<span className="badge" title="QR zones">
					<QrCode size={12} />
				</span>
			) : null}
			{zones.handwriting || zones.icr ? (
				<span className="badge" title="Handwriting zones">
					<Signature size={12} />
				</span>
			) : null}
			{template.hasDesign ? (
				<span className="badge" title="Printable design">
					<PenNib size={12} />
				</span>
			) : null}
		</>
	);
}

/**
 * One template in a grid. `onClick` makes the whole card a button (click,
 * Enter or Space), except for its own controls: the actions menu and the zoom
 * button keep their clicks. `selected` marks the template in use for processing.
 */
export function TemplateCard({
	template,
	selected,
	onClick,
	onZoom,
	actions,
	version,
	clickHint,
}: {
	template: TemplateSummary;
	selected?: boolean;
	onClick?: () => void;
	onZoom?: () => void;
	actions?: ReactNode;
	version?: string;
	/** What a click does, shown on the thumbnail while hovering (e.g. "Use for processing"). */
	clickHint?: string;
}) {
	const [w, h] = template.pageDimensions ?? [1240, 1754];
	// A click that only closes an open menu must not also choose the template.
	const menuWasOpen = useRef(false);
	const ownTarget = (event: React.SyntheticEvent) => {
		const target = event.target as HTMLElement;
		// Clicks from a portal (an open menu) bubble through React but are not inside the card.
		if (!event.currentTarget.contains(target)) return false;
		const control = target.closest(OWN_CONTROLS);
		return !control || control === event.currentTarget;
	};
	return (
		<article
			className={`tpl-card ${selected ? "selected" : ""} ${onClick ? "clickable" : ""} ${template.problem ? "has-problem" : ""}`}
			onMouseDown={() => (menuWasOpen.current = Boolean(document.querySelector(".menu[role='menu']")))}
			onClick={(event) => {
				if (!onClick || !ownTarget(event) || menuWasOpen.current) return;
				onClick();
			}}
			onKeyDown={(event) => {
				if (!onClick || event.target !== event.currentTarget || (event.key !== "Enter" && event.key !== " ")) return;
				event.preventDefault();
				onClick();
			}}
			aria-pressed={onClick ? Boolean(selected) : undefined}
			aria-label={onClick ? `${template.name}${selected ? ", in use" : ""}` : undefined}
			aria-disabled={onClick && template.problem ? true : undefined}
			role={onClick ? "button" : undefined}
			tabIndex={onClick ? 0 : undefined}
		>
			<div className="tpl-thumb" style={{ aspectRatio: `${Math.max(0.55, Math.min(1.6, w / h))}` }}>
				{template.hasThumbnail || !template.problem ? <img src={thumbnailUrl(template.id, version ?? template.updated)} alt="" loading="lazy" draggable={false} onError={(event) => ((event.currentTarget as HTMLImageElement).style.visibility = "hidden")} /> : null}
				{onClick && clickHint && !template.problem && (
					<span className="tpl-hover-hint" aria-hidden>
						<Play size={11} weight="fill" /> {clickHint}
					</span>
				)}
				{selected && (
					<span className="tpl-in-use">
						<Check size={12} weight="bold" /> In use
					</span>
				)}
				{onZoom && (
					<button
						type="button"
						className="tpl-zoom"
						aria-label={`Preview ${template.name} larger`}
						data-tip="Preview larger"
						data-tip-desc="Opens the sheet full size. Scroll to zoom, drag to move."
						// No stopPropagation: the card ignores clicks and keys from its own buttons, and
						// stopping native events here would hide them from document listeners (menus, tooltips).
						onClick={onZoom}
					>
						<MagnifyingGlassPlus size={15} weight="bold" />
					</button>
				)}
			</div>
			<div className="tpl-meta">
				<div className="tpl-meta-head">
					<h3 className="tpl-name" title={template.name}>
						{template.name}
					</h3>
					{actions && <span className="tpl-actions">{actions}</span>}
				</div>
				<p className="tpl-facts">
					<TemplateFactsText template={template} />
				</p>
				<div className="row wrap" style={{ gap: 6 }}>
					<TemplateBadges template={template} />
				</div>
				{template.problem && (
					<p className="tpl-problem">
						<Warning size={13} weight="fill" /> {template.problem}
					</p>
				)}
			</div>
		</article>
	);
}

/** The large preview image for a template: its full-size reference when it has one. */
export function templatePreviewSrc(template: TemplateSummary): { src: string; fallbackSrc: string } {
	const thumbnail = thumbnailUrl(template.id, template.updated);
	return { src: template.hasReference ? referenceUrl(template.id, template.updated) : thumbnail, fallbackSrc: thumbnail };
}

/**
 * Zoomable full-size preview of the templates in a list, with "Use this
 * template". ←/→ step through `templates`.
 */
export function TemplateLightbox({
	templates,
	index,
	onIndexChange,
	onClose,
	selectedId,
	onUse,
	useDisabledReason,
}: {
	templates: TemplateSummary[];
	index: number;
	onIndexChange: (index: number) => void;
	onClose: () => void;
	selectedId?: string;
	onUse: (template: TemplateSummary) => void;
	/** Why "Use this template" is unavailable right now (e.g. a run is in progress). */
	useDisabledReason?: string | null;
}) {
	const items = useMemo(() => templates.map((template) => ({ id: template.id, title: template.name, template, ...templatePreviewSrc(template) })), [templates]);
	return (
		<ImageLightbox
			items={items}
			index={index}
			onIndexChange={onIndexChange}
			onClose={onClose}
			details={({ template }) => (
				<div className="lightbox-details">
					<span className="small secondary-text">
						<TemplateFactsText template={template} />
					</span>
					<span className="row wrap" style={{ gap: 6 }}>
						{template.id === selectedId && (
							<span className="badge accent">
								<Check size={12} weight="bold" /> In use
							</span>
						)}
						<TemplateBadges template={template} />
					</span>
				</div>
			)}
			actions={({ template }) => {
				const reason = template.problem ? `This template cannot be used: ${template.problem}` : useDisabledReason ?? null;
				return (
					<span data-tip={reason ? "Not available" : "Use this template"} data-tip-desc={reason ?? "Selects it for processing."} className="lightbox-use">
						<Button variant="primary" size="sm" icon={<Play size={14} weight="fill" />} onClick={() => onUse(template)} disabled={Boolean(reason)}>
							Use this template
						</Button>
					</span>
				);
			}}
		/>
	);
}

export function TemplatePickerDialog({ open, onClose, templates, selectedId, onSelect }: { open: boolean; onClose: () => void; templates: TemplateSummary[]; selectedId: string; onSelect: (id: string) => void }) {
	const { toast } = useApp();
	const [query, setQuery] = useState("");
	const [zoomIndex, setZoomIndex] = useState<number | null>(null);
	const filtered = useMemo(() => {
		const needle = query.trim().toLowerCase();
		if (!needle) return templates;
		return templates.filter((item) => `${item.name} ${item.description}`.toLowerCase().includes(needle));
	}, [templates, query]);
	const choose = (template: TemplateSummary) => {
		if (template.problem) {
			toast("error", `“${template.name}” cannot be used`, template.problem);
			return;
		}
		setZoomIndex(null);
		onSelect(template.id);
		onClose();
	};
	return (
		<Dialog
			open={open}
			onClose={onClose}
			title="Choose a template"
			description="The template tells CRATOR where every bubble, barcode and handwriting box is on the sheet."
			size="xwide"
			footer={
				<>
					<Button
						variant="ghost"
						onClick={() => {
							onClose();
							navigate("templates");
						}}
					>
						Manage templates
					</Button>
					<Button onClick={onClose}>Close</Button>
				</>
			}
		>
			<div className="col gap-4">
				<div className="search-box">
					<MagnifyingGlass size={16} />
					<input className="input" placeholder="Search templates" value={query} onChange={(event) => setQuery(event.target.value)} autoFocus />
				</div>
				{filtered.length ? (
					<div className="tpl-grid">
						{filtered.map((template, index) => (
							<TemplateCard key={template.id} template={template} selected={template.id === selectedId} onClick={() => choose(template)} onZoom={() => setZoomIndex(index)} clickHint="Use this template" />
						))}
					</div>
				) : (
					<EmptyState icon={<SquaresFour size={22} />} title="No templates match">
						Try another name, or create a template in the Templates screen.
					</EmptyState>
				)}
			</div>
			{zoomIndex !== null && filtered.length > 0 && (
				<TemplateLightbox templates={filtered} index={Math.min(zoomIndex, filtered.length - 1)} onIndexChange={setZoomIndex} onClose={() => setZoomIndex(null)} selectedId={selectedId} onUse={choose} />
			)}
		</Dialog>
	);
}
