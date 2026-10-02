import { navigate } from "../lib/router";
import { Button, EmptyState } from "../ui";

export function DesignerEditor({ templateId }: { templateId: string | null; preset?: string | null }) {
	return (
		<div className="page">
			<EmptyState title="Sheet designer" actions={<Button onClick={() => navigate("templates")}>Back to templates</Button>}>
				{templateId ? `Editing ${templateId}` : "New sheet"}
			</EmptyState>
		</div>
	);
}
