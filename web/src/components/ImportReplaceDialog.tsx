import { Button, Dialog } from "../ui";

export type ImportChoice = "replace" | "keep" | "cancel";

/**
 * Importing a template whose name one of yours already has (owner, 14 November 2026: his template brought to the office
 * PCs again became "Final_Template (2)", and the column order set there stayed in the old one). Replace keeps the
 * template's place: batches made with it and the Process screen keep using it, and the previous version is kept in the
 * template-backups folder. Keep both adds the imported one under a new name, as before.
 */
export function ImportReplaceDialog({ name, fileName, onChoose }: { name: string | null; fileName: string; onChoose: (choice: ImportChoice) => void }) {
	return (
		<Dialog
			open={name !== null}
			onClose={() => onChoose("cancel")}
			title={`A template named “${name ?? ""}” already exists`}
			description={`${fileName} holds a template with the same name.`}
			footer={
				<>
					<Button onClick={() => onChoose("cancel")}>Cancel</Button>
					<Button onClick={() => onChoose("keep")}>Keep both</Button>
					<Button variant="primary" onClick={() => onChoose("replace")}>
						Replace (a backup is kept)
					</Button>
				</>
			}
		>
			<ul className="col gap-1 small">
				<li>
					<strong>Replace</strong>: the imported template takes the place of “{name}”. Batches made with it and the Process screen keep using it. The version here now is kept in the <span className="mono">template-backups</span> folder beside your templates.
				</li>
				<li>
					<strong>Keep both</strong>: the imported template is added under a new name, such as “{name} (2)”.
				</li>
			</ul>
		</Dialog>
	);
}
