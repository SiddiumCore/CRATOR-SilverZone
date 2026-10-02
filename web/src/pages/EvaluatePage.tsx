import type { Route } from "../lib/router";
import { EmptyState } from "../ui";

export function EvaluatePage({ route }: { route: Route }) {
	return (
		<div className="page">
			<EmptyState title="Evaluate">{route.query.get("dir") ?? "Choose results to grade"}</EmptyState>
		</div>
	);
}
