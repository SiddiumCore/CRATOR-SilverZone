import { useState } from "react";
import type { EvalItem, EvalSection } from "../api/evaluate";
import { num, questionLabel, sharePct } from "./model";

/** Score distribution: bars per histogram bin, with mean/median markers and a hover readout. */
export function Histogram({ edges, counts, mean, median, unit = "marks" }: { edges: number[]; counts: number[]; mean?: number | null; median?: number | null; unit?: string }) {
	const [hover, setHover] = useState<number | null>(null);
	const width = 640;
	const height = 220;
	// The top band holds the mean / median labels, so they never sit on a bar.
	const pad = { l: 34, r: 12, t: 32, b: 28 };
	const max = Math.max(1, ...counts);
	const lo = edges[0];
	const hi = edges[edges.length - 1];
	const x = (value: number) => pad.l + ((value - lo) / Math.max(1e-9, hi - lo)) * (width - pad.l - pad.r);
	const y = (value: number) => height - pad.b - (value / max) * (height - pad.t - pad.b);
	const ticks = niceTicks(0, max, 4);
	const labelEvery = Math.max(1, Math.ceil(edges.length / 9));
	// Whole-mark totals get one bar per mark (edges at k ± 0.5), and a single total one bar around it:
	// label each bar's mark under its centre. Edges are never rounded for a label (2.5 read "3",
	// -0.5 read "-1": labels one bar off).
	const single = edges.length === 2 && Math.abs(edges[1] - edges[0] - 1) < 1e-6;
	const perMark = single || (edges.length > 1 && edges.every((edge, index) => Math.abs(Math.abs(edge - Math.round(edge)) - 0.5) < 1e-6 && (index === 0 || Math.abs(edge - edges[index - 1] - 1) < 1e-6)));
	const showMedian = median !== null && median !== undefined && Math.abs(median - (mean ?? 0)) > (hi - lo) * 0.04;
	// Each label points away from the other marker (the median's label sits on the lower row, so it must
	// never reach across the mean line, which runs from the top); at the plot's edge a label turns inward.
	const LABEL_W = 84;
	const labelSide = (value: number, other: number | null | undefined) => {
		const prefer = other === null || other === undefined ? 1 : value >= other ? 1 : -1;
		const px = x(value);
		if (prefer > 0 && px + 4 + LABEL_W > width - pad.r) return -1;
		if (prefer < 0 && px - 4 - LABEL_W < pad.l) return 1;
		return prefer;
	};
	const meanSide = mean !== null && mean !== undefined ? labelSide(mean, showMedian ? median : null) : 1;
	const medianSide = showMedian ? labelSide(median!, mean) : 1;
	return (
		<div className="chart">
			<svg viewBox={`0 0 ${width} ${height}`} role="img" aria-label="Score distribution" onMouseLeave={() => setHover(null)}>
				{ticks.map((tick) => (
					<g key={tick}>
						<line x1={pad.l} x2={width - pad.r} y1={y(tick)} y2={y(tick)} className="chart-grid" />
						<text x={pad.l - 6} y={y(tick) + 3.5} className="chart-axis" textAnchor="end">
							{tick}
						</text>
					</g>
				))}
				{counts.map((count, index) => {
					const x0 = x(edges[index]) + 1;
					const x1 = x(edges[index + 1]) - 1;
					return (
						<g key={index} onMouseEnter={() => setHover(index)}>
							<rect x={x0 - 1} y={pad.t} width={x1 - x0 + 2} height={height - pad.t - pad.b} fill="transparent" />
							<rect x={x0} y={y(count)} width={Math.max(1, x1 - x0)} height={Math.max(0, height - pad.b - y(count))} rx={2} className={`chart-bar ${hover === index ? "hover" : ""}`} />
						</g>
					);
				})}
				{perMark
					? counts.map((_count, index) =>
							index % labelEvery === 0 ? (
								<text key={index} x={x((edges[index] + edges[index + 1]) / 2)} y={height - pad.b + 16} className="chart-axis" textAnchor="middle">
									{num((edges[index] + edges[index + 1]) / 2, 3)}
								</text>
							) : null,
						)
					: edges.map((edge, index) =>
							index % labelEvery === 0 ? (
								<text key={index} x={x(edge)} y={height - pad.b + 16} className="chart-axis" textAnchor="middle">
									{num(edge, 3)}
								</text>
							) : null,
						)}
				{mean !== null && mean !== undefined && (
					<g>
						<line x1={x(mean)} x2={x(mean)} y1={4} y2={height - pad.b} className="chart-marker mean" />
						<text x={x(mean) + 4 * meanSide} y={12} textAnchor={meanSide > 0 ? "start" : "end"} className="chart-marker-label">
							mean {num(mean)}
						</text>
					</g>
				)}
				{showMedian && (
					<g>
						<line x1={x(median!)} x2={x(median!)} y1={16} y2={height - pad.b} className="chart-marker median" />
						<text x={x(median!) + 4 * medianSide} y={25} textAnchor={medianSide > 0 ? "start" : "end"} className="chart-marker-label muted">
							median {num(median)}
						</text>
					</g>
				)}
			</svg>
			<div className="chart-readout small muted" aria-live="polite">
				{hover !== null ? (
					<>
						<strong className="num">{counts[hover]}</strong> {counts[hover] === 1 ? "student" : "students"} scored{" "}
						{perMark ? num((edges[hover] + edges[hover + 1]) / 2, 3) : `${num(edges[hover], 3)} to ${num(edges[hover + 1], 3)}`} {unit}
					</>
				) : (
					<>Hover a bar to see how many students fall in that range.</>
				)}
			</div>
		</div>
	);
}

/** Horizontal bars with counts and shares (grade distribution, sets). */
export function HBars({ items, total }: { items: Array<{ label: string; value: number; tone?: string }>; total: number }) {
	const max = Math.max(1, ...items.map((item) => item.value));
	return (
		<div className="hbars">
			{items.map((item) => (
				<div key={item.label} className="hbar">
					<span className="hbar-label" title={item.label}>
						{item.label}
					</span>
					<span className="hbar-track">
						<span className={`hbar-fill ${item.tone ?? ""}`} style={{ width: `${(item.value / max) * 100}%` }} />
					</span>
					<span className="hbar-value num">
						{item.value}
						<span className="muted"> · {sharePct(total ? (item.value / total) * 100 : 0, 0)}</span>
					</span>
				</div>
			))}
		</div>
	);
}

/** Section performance: mean % bar with the interquartile range drawn as a band. */
export function SectionBars({ sections }: { sections: EvalSection[] }) {
	return (
		<div className="section-bars">
			{sections.map((section) => {
				const box = section.percents;
				const clamp = (value: number) => Math.max(0, Math.min(100, value));
				return (
					<div key={section.name} className="section-bar">
						<div className="row between">
							<span className="small strong truncate">{section.name}</span>
							<span className="small num muted">
								avg {num(section.mean)} / {num(section.maxMarks, 2)} · <strong className="text">{num(section.meanPercent, 1)}%</strong>
							</span>
						</div>
						<div className="section-track" title={box ? `Middle half of students: ${num(box.q1, 0)}% to ${num(box.q3, 0)}%` : undefined}>
							{box && <span className="section-iqr" style={{ left: `${clamp(box.q1)}%`, width: `${Math.max(1, clamp(box.q3) - clamp(box.q1))}%` }} />}
							<span className="section-mean" style={{ width: `${clamp(section.meanPercent ?? 0)}%` }} />
							{box && <span className="section-median" style={{ left: `${clamp(box.median)}%` }} />}
						</div>
					</div>
				);
			})}
			<div className="xsmall muted row" style={{ gap: 14 }}>
				<span className="legend-dot mean" /> Average
				<span className="legend-dot iqr" /> Middle half of students
				<span className="legend-tick" /> Median
			</div>
		</div>
	);
}

/** Item map: difficulty (share correct) against discrimination. Click a dot to inspect it. */
export function ItemMap({ items, selected, onSelect }: { items: EvalItem[]; selected: string | null; onSelect: (question: string) => void }) {
	const width = 420;
	const height = 240;
	const pad = { l: 36, r: 12, t: 12, b: 30 };
	const x = (p: number) => pad.l + p * (width - pad.l - pad.r);
	const yMin = -0.4;
	const yMax = 1;
	const y = (d: number) => pad.t + ((yMax - Math.max(yMin, Math.min(yMax, d))) / (yMax - yMin)) * (height - pad.t - pad.b);
	const tone = (item: EvalItem) =>
		item.flags.includes("possible_miskey") || item.flags.includes("negative_discrimination") ? "danger" : item.flags.includes("low_discrimination") || item.flags.includes("too_hard") ? "warning" : "ok";
	return (
		<div className="chart">
			<svg viewBox={`0 0 ${width} ${height}`} role="img" aria-label="Question difficulty and discrimination">
				<rect x={x(0.3)} y={y(1)} width={x(0.9) - x(0.3)} height={y(0.2) - y(1)} className="chart-zone" />
				{[0, 0.25, 0.5, 0.75, 1].map((tick) => (
					<g key={`x${tick}`}>
						<line x1={x(tick)} x2={x(tick)} y1={pad.t} y2={height - pad.b} className="chart-grid" />
						<text x={x(tick)} y={height - pad.b + 14} className="chart-axis" textAnchor="middle">
							{Math.round(tick * 100)}%
						</text>
					</g>
				))}
				{[-0.2, 0, 0.2, 0.4, 0.6, 0.8, 1].map((tick) => (
					<g key={`y${tick}`}>
						<line x1={pad.l} x2={width - pad.r} y1={y(tick)} y2={y(tick)} className={`chart-grid ${tick === 0 ? "strong" : ""}`} />
						<text x={pad.l - 6} y={y(tick) + 3.5} className="chart-axis" textAnchor="end">
							{tick.toFixed(1)}
						</text>
					</g>
				))}
				<text x={(width + pad.l) / 2} y={height - 3} className="chart-axis" textAnchor="middle">
					Students who got it right
				</text>
				{items
					.filter((item) => item.p !== null && item.D !== null)
					.map((item) => (
						<circle
							key={item.question}
							cx={x(item.p ?? 0)}
							cy={y(item.D ?? 0)}
							r={selected === item.question ? 6 : 4}
							className={`chart-dot ${tone(item)} ${selected === item.question ? "selected" : ""}`}
							onClick={() => onSelect(item.question)}
						>
							<title>
								Q{questionLabel(item.question)}: {Math.round((item.p ?? 0) * 100)}% correct, discrimination {num(item.D, 2)}
							</title>
						</circle>
					))}
			</svg>
			<div className="chart-readout xsmall muted">Shaded area = healthy questions (30–90% correct, discrimination above 0.2). Dots low or below zero need a look.</div>
		</div>
	);
}

/** Option shares for one question, key highlighted. */
export function OptionShares({ item }: { item: EvalItem }) {
	const options = Object.entries(item.options ?? {});
	const keySet = new Set((item.keyOptions ?? []).map(String));
	const rows: Array<{ label: string; share: number; key: boolean }> = options.map(([label, share]) => ({ label, share, key: keySet.has(label) }));
	rows.push({ label: "Blank", share: item.blank, key: false });
	if (item.multi > 0) rows.push({ label: "Multiple", share: item.multi, key: false });
	return (
		<div className="option-shares">
			{rows.map((row) => (
				<div key={row.label} className={`option-share ${row.key ? "key" : ""}`}>
					<span className="option-share-label">{row.label}</span>
					<span className="option-share-track">
						<span className="option-share-fill" style={{ width: `${Math.round(row.share * 100)}%` }} />
					</span>
					<span className="num small">{Math.round(row.share * 100)}%</span>
				</div>
			))}
		</div>
	);
}

function niceTicks(lo: number, hi: number, count: number): number[] {
	const span = Math.max(1, hi - lo);
	const raw = span / count;
	const magnitude = Math.pow(10, Math.floor(Math.log10(raw)));
	// Ticks count students: whole numbers only (a 0.5 step rounded gave 0, 1, 1 and a duplicate key).
	const step = Math.max(1, [1, 2, 5, 10].map((m) => m * magnitude).find((candidate) => candidate >= raw) ?? raw);
	const ticks: number[] = [];
	for (let value = Math.ceil(lo / step) * step; value <= hi + 1e-9; value += step) ticks.push(Math.round(value));
	return ticks;
}
