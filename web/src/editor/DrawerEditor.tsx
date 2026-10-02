import { navigate } from "../lib/router";
import { Button, EmptyState } from "../ui";

export function DrawerEditor({ templateId }: { templateId: string | null }) {
	return (
		<div className="page">
			<EmptyState title="Template drawer" actions={<Button onClick={() => navigate("templates")}>Back to templates</Button>}>
				{templateId ? `Editing ${templateId}` : "New template from a scanned sheet"}
			</EmptyState>
		</div>
	);
}
