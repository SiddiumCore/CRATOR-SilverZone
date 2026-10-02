import { navigate } from "../lib/router";
import { Button, EmptyState } from "../ui";

export function PrintPage({ templateId }: { templateId: string }) {
	return (
		<div className="page">
			<EmptyState title="Print sheets" actions={<Button onClick={() => navigate("templates")}>Back to templates</Button>}>
				{templateId}
			</EmptyState>
		</div>
	);
}
