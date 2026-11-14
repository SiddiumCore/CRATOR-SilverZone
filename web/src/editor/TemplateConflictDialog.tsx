import { Button, Dialog } from "../ui";

function words(items: string[]): string {
	return items.length <= 1 ? (items[0] ?? "") : `${items.slice(0, -1).join(", ")} and ${items[items.length - 1]}`;
}

/**
 * The template was saved somewhere else since this tab opened it, and both changed the same part, or parts that belong
 * together such as the boxes and the sheet they sit on (owner, 14 November 2026: an Edit template tab wrote its old copy
 * over a column order saved on the Results screen; lib/templateMerge.ts LINKED_GROUPS). Nothing has been
 * written: Reload shows the template as saved (this tab's changes are lost), Save mine anyway writes this tab's
 * template over it (what was changed elsewhere is lost, and the dialog says what), Cancel keeps both as they are.
 */
export function TemplateConflictDialog({
	open,
	conflicts,
	theirs,
	busy,
	onReload,
	onOverwrite,
	onCancel,
}: {
	open: boolean;
	/** What both changed, or changed one there and one here where they belong together (lib/templateMerge.ts labels). */
	conflicts: string[];
	/** Everything that was changed elsewhere (lost with Save mine anyway). */
	theirs: string[];
	busy: boolean;
	onReload: () => void;
	onOverwrite: () => void;
	onCancel: () => void;
}) {
	return (
		<Dialog
			open={open}
			onClose={() => !busy && onCancel()}
			title="This template was changed somewhere else"
			description="Since you opened it here, it was saved in another tab or by the Results screen's Column order. Nothing has been saved yet."
			dismissable={!busy}
			footer={
				<>
					<Button onClick={onCancel} disabled={busy}>
						Cancel
					</Button>
					<Button onClick={onReload} disabled={busy}>
						Reload
					</Button>
					<Button variant="danger" onClick={onOverwrite} loading={busy}>
						Save mine anyway
					</Button>
				</>
			}
		>
			<div className="col gap-2 small">
				<p>
					The changes made there and here meet in <strong>{words(conflicts)}</strong> (the same part, or parts that belong together,
					such as the boxes and the sheet they sit on), so CRATOR cannot keep both.
				</p>
				<ul className="col gap-1">
					<li>
						<strong>Reload</strong> shows the template as it is saved now. Your changes in this tab are lost.
					</li>
					<li>
						<strong>Save mine anyway</strong> saves this tab's template. What was changed somewhere else is lost: {words(theirs)}.
					</li>
					<li>
						<strong>Cancel</strong> keeps your changes here, unsaved, and the saved template as it is.
					</li>
				</ul>
			</div>
		</Dialog>
	);
}
