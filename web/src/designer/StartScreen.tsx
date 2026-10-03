import { useEffect, useState } from "react";
import { ArrowRight, CaretLeft } from "@phosphor-icons/react";
import { errorMessage } from "../api/http";
import { listDesignPresets, type DesignPreset } from "../api/design";
import { thumbnailUrl } from "../api/platform";
import { navigate } from "../lib/router";
import { IconButton, Notice } from "../ui";

function cleanDescription(text: string): string {
	const cleaned = text.replace(/^Designer starter:\s*/i, "").replace(/^A4,\s*/i, "");
	return cleaned.charAt(0).toUpperCase() + cleaned.slice(1);
}

function BlankArt() {
	return (
		<svg viewBox="0 0 210 297" className="dz-blank-art" aria-hidden>
			<rect x="0" y="0" width="210" height="297" fill="#fff" />
			{[
				[10.5, 10.5],
				[199.5, 10.5],
				[199.5, 286.5],
				[10.5, 286.5],
			].map(([cx, cy]) => (
				<g key={`${cx}-${cy}`}>
					<circle cx={cx} cy={cy} r={4.5} fill="#111" />
					<circle cx={cx} cy={cy} r={3.5} fill="#fff" />
					<circle cx={cx} cy={cy} r={2.6} fill="#111" />
					<circle cx={cx} cy={cy} r={1.7} fill="#fff" />
					<circle cx={cx} cy={cy} r={0.9} fill="#111" />
				</g>
			))}
			<rect x="22" y="22" width="166" height="253" rx="3" fill="none" stroke="#0d7480" strokeOpacity="0.35" strokeDasharray="4 3" strokeWidth="0.8" />
		</svg>
	);
}

export function StartScreen() {
	const [presets, setPresets] = useState<DesignPreset[] | null>(null);
	const [error, setError] = useState<string | null>(null);

	useEffect(() => {
		listDesignPresets()
			.then((response) => setPresets(response.presets))
			.catch((loadError) => {
				setPresets([]);
				setError(errorMessage(loadError, "Starters could not be loaded."));
			});
	}, []);

	return (
		<div className="page">
			<div className="page-inner dz-start">
				<div className="page-head">
					<div className="row top" style={{ gap: 12 }}>
						<IconButton label="Back to templates" onClick={() => navigate("templates")}>
							<CaretLeft size={16} />
						</IconButton>
						<div>
							<h1>Design a new answer sheet</h1>
							<p className="lede">Start from a blank page or a polished starter. Everything stays editable, and saving makes it one of your templates, ready to print and scan.</p>
						</div>
					</div>
				</div>
				{error && <Notice tone="error">{error}</Notice>}
				<div className="dz-start-grid">
					<button type="button" className="dz-start-card blank" onClick={() => navigate("templates/design", { preset: "blank" })}>
						<div className="dz-start-thumb">
							<BlankArt />
						</div>
						<div className="dz-start-meta">
							<h3>Blank A4 sheet</h3>
							<p>Corner markers only. Add exactly the blocks you need.</p>
							<span className="dz-start-go">
								Start blank <ArrowRight size={14} />
							</span>
						</div>
					</button>
					{presets === null
						? [0, 1, 2, 3].map((index) => <div key={index} className="skeleton dz-start-skeleton" />)
						: presets.map((preset) => (
								<button key={preset.id} type="button" className="dz-start-card" onClick={() => navigate("templates/design", { preset: preset.id })}>
									<div className="dz-start-thumb">
										<img src={thumbnailUrl(preset.id)} alt="" loading="lazy" onError={(event) => ((event.currentTarget as HTMLImageElement).style.visibility = "hidden")} />
									</div>
									<div className="dz-start-meta">
										<h3>{preset.name.replace(" - ", " · ")}</h3>
										<p>{cleanDescription(preset.description)}</p>
										<span className="dz-start-go">
											Use this starter <ArrowRight size={14} />
										</span>
									</div>
								</button>
							))}
				</div>
			</div>
		</div>
	);
}
