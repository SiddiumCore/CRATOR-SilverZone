import { useCallback, useEffect, useState } from "react";
import { lookAtForms, type FormLook } from "../api/platform";
import { watchFormLook, type FormLookWords } from "../lib/formLook";
import { Button, Notice } from "../ui";

/**
 * Whether the first sheets of the scans folder look like the template, asked in the background (GET /api/batches/form):
 * null until it is known, and again as soon as the folder, the template or `version` changes (an answer for an earlier
 * choice is never shown). Asked again, with the answer staying until the next one is there, when the window comes back to
 * the front (the scans may have been changed in Explorer) and on `askAgain` (the same folder or template chosen again):
 * the agent looks again only when something changed. Nothing waits for it: an agent that does not answer simply gives no
 * warning.
 */
export function useFormLook(input: string | null, templateId: string | null, version: string): [FormLook | null, askAgain: () => void] {
	const [found, setFound] = useState<{ key: string; look: FormLook } | null>(null);
	const [asked, setAsked] = useState(0);
	const askAgain = useCallback(() => setAsked((count) => count + 1), []);
	useEffect(() => {
		window.addEventListener("focus", askAgain);
		return () => window.removeEventListener("focus", askAgain);
	}, [askAgain]);
	const key = input && templateId ? JSON.stringify([input, templateId, version]) : "";
	useEffect(() => {
		if (!input || !templateId) return;
		return watchFormLook(() => lookAtForms(input, templateId), (look) => setFound({ key, look }));
	}, [key, asked]); // eslint-disable-line react-hooks/exhaustive-deps
	return [found && found.key === key ? found.look : null, askAgain];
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
