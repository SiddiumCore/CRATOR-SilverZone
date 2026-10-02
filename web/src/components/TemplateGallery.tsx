import { ReactNode, useMemo, useState } from "react";
import { Barcode, MagnifyingGlass, PenNib, QrCode, SealCheck, Signature, SquaresFour, Warning } from "@phosphor-icons/react";
import { thumbnailUrl, type TemplateSummary } from "../api/platform";
import { navigate } from "../lib/router";
import { Button, Dialog, EmptyState } from "../ui";

export function templateFacts(template: TemplateSummary): string {
	const parts: string[] = [];
	if (template.questions) parts.push(`${template.questions} question${template.questions === 1 ? "" : "s"}`);
	const zones = template.zones ?? ({} as TemplateSummary["zones"]);
	if (zones.barcode) parts.push(`${zones.barcode} barcode${zones.barcode === 1 ? "" : "s"}`);
	if (zones.qr) parts.push(`${zones.qr} QR`);
	if (zones.icr) parts.push(`${zones.icr} ICR`);
	if (zones.handwriting) parts.push(`${zones.handwriting} handwriting`);
	if (!parts.length) parts.push(`${template.fields ?? 0} fields`);
	return parts.join(" · ");
}

const SOURCE_LABEL: Record<string, string> = { designer: "Designed", drawer: "Drawn", legacy: "Imported" };

export function TemplateCard({ template, selected, onClick, actions, version }: { template: TemplateSummary; selected?: boolean; onClick?: () => void; actions?: ReactNode; version?: string }) {
	const [w, h] = template.pageDimensions ?? [1240, 1754];
	const zones = template.zones ?? ({} as TemplateSummary["zones"]);
	return (
		<article className={`tpl-card ${selected ? "selected" : ""} ${onClick ? "clickable" : ""}`} onClick={onClick} aria-pressed={onClick ? selected : undefined} role={onClick ? "button" : undefined} tabIndex={onClick ? 0 : undefined} onKeyDown={(event) => onClick && (event.key === "Enter" || event.key === " ") && (event.preventDefault(), onClick())}>
			<div className="tpl-thumb" style={{ aspectRatio: `${Math.max(0.55, Math.min(1.6, w / h))}` }}>
				{template.hasThumbnail || !template.problem ? <img src={thumbnailUrl(template.id, version ?? template.updated)} alt="" loading="lazy" onError={(event) => ((event.currentTarget as HTMLImageElement).style.visibility = "hidden")} /> : null}
				{selected && <span className="tpl-selected-mark" aria-hidden />}
			</div>
			<div className="tpl-meta">
				<div className="row between top">
					<h3 className="truncate" title={template.name}>
						{template.name}
					</h3>
					{actions}
				</div>
				<p className="tpl-facts">{templateFacts(template)}</p>
				<div className="row wrap" style={{ gap: 6 }}>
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

export function TemplatePickerDialog({ open, onClose, templates, selectedId, onSelect }: { open: boolean; onClose: () => void; templates: TemplateSummary[]; selectedId: string; onSelect: (id: string) => void }) {
	const [query, setQuery] = useState("");
	const filtered = useMemo(() => {
		const needle = query.trim().toLowerCase();
		if (!needle) return templates;
		return templates.filter((item) => `${item.name} ${item.description}`.toLowerCase().includes(needle));
	}, [templates, query]);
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
						{filtered.map((template) => (
							<TemplateCard
								key={template.id}
								template={template}
								selected={template.id === selectedId}
								onClick={() => {
									if (template.problem) return;
									onSelect(template.id);
									onClose();
								}}
							/>
						))}
					</div>
				) : (
					<EmptyState icon={<SquaresFour size={22} />} title="No templates match">
						Try another name, or create a template in the Templates screen.
					</EmptyState>
				)}
			</div>
		</Dialog>
	);
}
