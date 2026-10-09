import { Fragment, memo, ReactNode, useState } from "react";
import {
	ArrowSquareOut,
	ArrowUpRight,
	BookOpen,
	ChalkboardTeacher,
	ChartBar,
	CornersOut,
	Gear,
	Image as ImageIcon,
	Info,
	Keyboard,
	Lightbulb,
	LinkSimple,
	ListChecks,
	Palette,
	PencilRuler,
	Play,
	Printer,
	Question,
	Rocket,
	SquaresFour,
	Toolbox,
	Warning,
	type Icon,
} from "@phosphor-icons/react";
import { guideHref } from "./GuideLink";
import type { Block, CalloutKind, Chapter, Inline, Section, Topic } from "./parse";

/*
 * Renders the parsed guide tree as React elements (no HTML strings). Unknown
 * link targets render as plain text; a screenshot that has not been captured
 * yet renders as a tidy placeholder with its id and caption.
 */

export type RenderContext = {
	/** Words to mark (after opening a search result); null = none. */
	hl: RegExp | null;
	/** Open a guide section or chapter inside the guide. */
	go: (id: string) => void;
	shotUrl: (id: string) => string | undefined;
	openShot: (id: string) => void;
	/** Load screenshots now instead of when scrolled near (printing). */
	eager: boolean;
};

const ICONS: Record<string, Icon> = { Rocket, Play, ListChecks, ChartBar, SquaresFour, PencilRuler, Palette, Printer, Toolbox, Gear, Keyboard, BookOpen, Question };

export function ChapterIcon({ name, size = 18 }: { name: string; size?: number }) {
	const Glyph = ICONS[name] ?? BookOpen;
	return <Glyph size={size} />;
}

/** DOM id of a heading: prefixed so guide ids never clash with other ids on the page. */
export function anchorDomId(id: string): string {
	return `gd-${id}`;
}

// ------------------------------------------------------------------ inline

function marked(value: string, hl: RegExp | null): ReactNode {
	if (!hl) return value;
	const parts = value.split(hl);
	if (parts.length === 1) return value;
	return parts.map((part, index) =>
		index % 2 ? (
			<mark key={index} className="gd-hit">
				{part}
			</mark>
		) : (
			part
		),
	);
}

export function Keys({ keys }: { keys: string[] }) {
	return (
		<span className="gd-keys">
			{keys.map((key, index) => (
				<Fragment key={index}>
					{index > 0 && <span className="gd-keys-plus">+</span>}
					<kbd>{key}</kbd>
				</Fragment>
			))}
		</span>
	);
}

type Target = { kind: "guide"; id: string } | { kind: "app"; route: string } | { kind: "web"; url: string };

function linkTarget(href: string): Target | null {
	if (href.startsWith("guide:")) {
		const id = href.slice(6).trim();
		return id ? { kind: "guide", id } : null;
	}
	if (href.startsWith("#") && href.length > 1 && !href.startsWith("#/")) return { kind: "guide", id: href.slice(1) };
	if (href.startsWith("app:")) {
		const route = href.slice(4).trim().replace(/^#?\/?/, "");
		return route ? { kind: "app", route } : null;
	}
	if (/^(https?:\/\/|mailto:)/i.test(href)) return { kind: "web", url: href };
	return null;
}

function GuideAnchor({ href, ctx, children }: { href: string; ctx: RenderContext; children: ReactNode }) {
	const legal = /^\/(privacy|terms|refund|contact)\/?$/.exec(href);
	if (legal) return (
		<a className="gd-link" href={href} onClick={(event) => {
			event.preventDefault();
			window.dispatchEvent(new CustomEvent("crator-legal", { detail: legal[1] }));
		}}>{children}</a>
	);
	const target = linkTarget(href);
	if (!target) return <span>{children}</span>;
	if (target.kind === "guide") {
		return (
			<a
				className="gd-link"
				href={guideHref(target.id)}
				onClick={(event) => {
					// Ctrl/Shift/middle click keep the browser's own behaviour (new tab or window).
					if (event.button !== 0 || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
					event.preventDefault();
					ctx.go(target.id);
				}}
			>
				{children}
			</a>
		);
	}
	if (target.kind === "app") {
		return (
			<a className="gd-link gd-link-app" href={`#/${target.route}`}>
				{children}
				<ArrowUpRight size={12} weight="bold" className="gd-link-icon" aria-hidden />
			</a>
		);
	}
	return (
		<a className="gd-link" href={target.url} target="_blank" rel="noopener noreferrer">
			{children}
			<ArrowSquareOut size={12} weight="bold" className="gd-link-icon" aria-hidden />
		</a>
	);
}

function InlineShot({ src, alt, ctx }: { src: string; alt: string; ctx: RenderContext }) {
	const id = src.startsWith("shot:") ? src.slice(5).trim() : "";
	const url = id ? ctx.shotUrl(id) : undefined;
	if (!url) return <span className="gd-inline-shot missing">{alt || id || src}</span>;
	return (
		<button type="button" className="gd-inline-shot" onClick={() => ctx.openShot(id)}>
			<ImageIcon size={14} aria-hidden />
			{alt || "Screenshot"}
		</button>
	);
}

export function renderInlines(nodes: Inline[], ctx: RenderContext): ReactNode[] {
	return nodes.map((node, index) => {
		switch (node.t) {
			case "text":
				return <Fragment key={index}>{marked(node.v, ctx.hl)}</Fragment>;
			case "strong":
				return <strong key={index}>{renderInlines(node.c, ctx)}</strong>;
			case "em":
				return <em key={index}>{renderInlines(node.c, ctx)}</em>;
			case "code":
				return (
					<code key={index} className="gd-code">
						{marked(node.v, ctx.hl)}
					</code>
				);
			case "keys":
				return <Keys key={index} keys={node.keys} />;
			case "br":
				return <br key={index} />;
			case "link":
				return (
					<GuideAnchor key={index} href={node.href} ctx={ctx}>
						{renderInlines(node.c, ctx)}
					</GuideAnchor>
				);
			case "image":
				return <InlineShot key={index} src={node.src} alt={node.alt} ctx={ctx} />;
			default:
				return null;
		}
	});
}

// ------------------------------------------------------------------- blocks

const CALLOUTS: Record<CalloutKind, { label: string; icon: ReactNode }> = {
	tip: { label: "Tip", icon: <Lightbulb size={16} weight="fill" /> },
	note: { label: "Note", icon: <Info size={16} weight="fill" /> },
	warning: { label: "Warning", icon: <Warning size={16} weight="fill" /> },
	example: { label: "Example", icon: <ChalkboardTeacher size={16} weight="fill" /> },
};

function Figure({ block, ctx }: { block: Extract<Block, { t: "figure" }>; ctx: RenderContext }) {
	const [broken, setBroken] = useState(false);
	const id = block.src.startsWith("shot:") ? block.src.slice(5).trim() : "";
	const url = id ? ctx.shotUrl(id) : undefined;
	const caption = block.caption.length ? <figcaption>{renderInlines(block.caption, ctx)}</figcaption> : null;
	if (!url || broken) {
		return (
			<figure className="gd-figure missing">
				<div className="gd-shot-missing" role="img" aria-label={`Screenshot not added yet: ${block.alt || id}`}>
					<ImageIcon size={22} aria-hidden />
					<span>Screenshot not added yet</span>
					<code>{id || block.src}</code>
				</div>
				{caption}
			</figure>
		);
	}
	return (
		<figure className="gd-figure">
			<button type="button" className="gd-shot" onClick={() => ctx.openShot(id)} aria-label={`Enlarge screenshot: ${block.alt}`}>
				{/* Screenshots are captured at twice their on-screen size. A 2x-only source shows them at half their pixels on every display (a plain src would count as 1x), so crops keep their real size and full windows fill the column. */}
				<img srcSet={`${url} 2x`} alt={block.alt} loading={ctx.eager ? "eager" : "lazy"} decoding="async" onError={() => setBroken(true)} />
				<span className="gd-shot-zoom" aria-hidden>
					<CornersOut size={14} weight="bold" />
				</span>
			</button>
			{caption}
		</figure>
	);
}

export function renderBlocks(blocks: Block[], ctx: RenderContext): ReactNode[] {
	return blocks.map((block, index) => {
		switch (block.t) {
			case "p":
				return <p key={index}>{renderInlines(block.c, ctx)}</p>;
			case "heading": {
				// Only top-level ## and ### are sections; any other heading is a plain sub-heading.
				const Tag = block.level >= 6 ? "h6" : block.level === 5 ? "h5" : "h4";
				return (
					<Tag key={index} className="gd-minor-heading">
						{renderInlines(block.c, ctx)}
					</Tag>
				);
			}
			case "list": {
				const items = block.items.map((item, itemIndex) => (
					<li key={itemIndex}>
						{renderInlines(item.c, ctx)}
						{item.children.length > 0 && renderBlocks(item.children, ctx)}
					</li>
				));
				return block.ordered ? (
					<ol key={index} className="gd-ol" start={block.start !== 1 ? block.start : undefined}>
						{items}
					</ol>
				) : (
					<ul key={index} className="gd-ul">
						{items}
					</ul>
				);
			}
			case "table":
				return (
					<div key={index} className="gd-table-wrap">
						<table className="gd-table">
							<thead>
								<tr>
									{block.head.map((cell, column) => (
										<th key={column} style={block.align[column] ? { textAlign: block.align[column] as "left" | "center" | "right" } : undefined}>
											{renderInlines(cell, ctx)}
										</th>
									))}
								</tr>
							</thead>
							<tbody>
								{block.rows.map((row, rowIndex) => (
									<tr key={rowIndex}>
										{row.map((cell, column) => (
											<td key={column} style={block.align[column] ? { textAlign: block.align[column] as "left" | "center" | "right" } : undefined}>
												{renderInlines(cell, ctx)}
											</td>
										))}
									</tr>
								))}
							</tbody>
						</table>
					</div>
				);
			case "callout": {
				const kind = CALLOUTS[block.kind];
				return (
					<aside key={index} className={`gd-callout ${block.kind}`} role="note" aria-label={kind.label}>
						<div className="gd-callout-head">
							{kind.icon}
							<span>{kind.label}</span>
						</div>
						<div className="gd-callout-body">{renderBlocks(block.c, ctx)}</div>
					</aside>
				);
			}
			case "quote":
				return (
					<blockquote key={index} className="gd-quote">
						{renderBlocks(block.c, ctx)}
					</blockquote>
				);
			case "figure":
				return <Figure key={index} block={block} ctx={ctx} />;
			case "code":
				return (
					<pre key={index} className="gd-pre">
						<code>{block.v}</code>
					</pre>
				);
			case "hr":
				return <hr key={index} className="gd-hr" />;
			default:
				return null;
		}
	});
}

// ----------------------------------------------------------------- sections

function TopicHeading({ topic, level, ctx, flash, withIds, onCopy }: { topic: Topic; level: 2 | 3; ctx: RenderContext; flash: boolean; withIds: boolean; onCopy: (topic: Topic) => void }) {
	const Tag = level === 2 ? "h2" : "h3";
	return (
		<Tag id={withIds ? anchorDomId(topic.id) : undefined} data-anchor={withIds ? topic.id : undefined} className={`gd-heading ${flash ? "gd-flash" : ""}`}>
			<span className="gd-heading-text">{renderInlines(topic.c, ctx)}</span>
			{withIds && (
				<button type="button" className="gd-anchor" onClick={() => onCopy(topic)} aria-label={`Copy link to “${topic.title}”`} data-tip="Copy link to this section">
					<LinkSimple size={15} weight="bold" />
				</button>
			)}
		</Tag>
	);
}

type SectionProps = {
	section: Section;
	base: RenderContext;
	/** Highlight only reaches the topic it was opened for. */
	hl: RegExp | null;
	hlTopic: string | null;
	flash: string | null;
	withIds: boolean;
	onCopy: (topic: Topic) => void;
};

/** One `##` section with its `###` sub-sections. Memoised: scrolling and highlighting re-render only the section concerned. */
const SectionView = memo(function SectionView({ section, base, hl, hlTopic, flash, withIds, onCopy }: SectionProps) {
	const ctxFor = (id: string) => (hl && hlTopic === id ? { ...base, hl } : base);
	const own = ctxFor(section.id);
	return (
		<section className="gd-section">
			<TopicHeading topic={section} level={2} ctx={own} flash={flash === section.id} withIds={withIds} onCopy={onCopy} />
			{renderBlocks(section.blocks, own)}
			{section.subs.map((sub, index) => {
				const ctx = ctxFor(sub.id);
				return (
					// Position keys: a duplicated id in a chapter (a content mistake) must not confuse React.
					<div key={index} className="gd-sub">
						<TopicHeading topic={sub} level={3} ctx={ctx} flash={flash === sub.id} withIds={withIds} onCopy={onCopy} />
						{renderBlocks(sub.blocks, ctx)}
					</div>
				);
			})}
		</section>
	);
});

/** A chapter's introduction and sections. `withIds` is off for print copies (ids must stay unique on the page). */
export function ChapterBody({ chapter, base, hl, hlTopic, flash, withIds, onCopy }: { chapter: Chapter; base: RenderContext; hl: RegExp | null; hlTopic: string | null; flash: string | null; withIds: boolean; onCopy: (topic: Topic) => void }) {
	const owns = (section: Section, id: string | null) => id !== null && (id === section.id || section.subs.some((sub) => sub.id === id));
	return (
		<>
			{renderBlocks(chapter.intro, hl && hlTopic === chapter.id ? { ...base, hl } : base)}
			{chapter.sections.map((section, index) => (
				<SectionView
					key={index}
					section={section}
					base={base}
					hl={owns(section, hlTopic) ? hl : null}
					hlTopic={owns(section, hlTopic) ? hlTopic : null}
					flash={owns(section, flash) ? flash : null}
					withIds={withIds}
					onCopy={onCopy}
				/>
			))}
		</>
	);
}
