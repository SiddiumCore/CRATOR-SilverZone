import { useEffect, useState } from "react";
import { lookAtForms, type FormLook } from "../api/platform";
import { watchFormLook, type FormLookWords } from "../lib/formLook";
import { Button, Notice } from "../ui";

/**
 * Whether the first sheets of the scans folder look like the template, asked in the background (GET /api/batches/form):
 * null until it is known, and again as soon as the folder, the template or `version` changes (an answer for an earlier
 * choice is never shown). Nothing waits for it: an agent that does not answer simply gives no warning.
 */
export function useFormLook(input: string | null, templateId: string | null, version: string): FormLook | null {
	const [found, setFound] = useState<{ key: string; look: FormLook } | null>(null);
	const key = input && templateId ? JSON.stringify([input, templateId, version]) : "";
	useEffect(() => {
		if (!input || !templateId) return;
		return watchFormLook(() => lookAtForms(input, templateId), (look) => setFound({ key, look }));
	}, [key]); // eslint-disable-line react-hooks/exhaustive-deps
	return found && found.key === key ? found.look : null;
}

/** The warning beside the template choice. Start is not blocked. */
export function FormLookNotice({ words, onUse }: { words: FormLookWords; onUse: (id: string, name: string) => void }) {
	const use = words.use;
	return (
		<div className="form-look">
			<Notice tone="warning" title={words.title} action={use ? <Button size="sm" onClick={() => onUse(use.id, use.name)}>Use that template</Button> : undefined}>
				{words.text} {words.advice}
			</Notice>
		</div>
	);
}
