import { useEffect, useState, type ReactNode } from "react";
import { Eye, EyeSlash } from "@phosphor-icons/react";
import { saveGeminiApiKey, type GeminiSettings } from "../api/agent";
import { errorMessage } from "../api/http";
import { useApp } from "../lib/store";
import { Button, Dialog, IconButton, Notice } from "../ui";

/** The shortest key the agent accepts (PUT /gemini/settings). */
export const MIN_KEY_LENGTH = 16;

/** Where a saved key is kept on this computer. */
export function keyStore(platform: string): string {
	return platform === "macos" ? "your login Keychain" : "Windows Credential Manager";
}

/** A box for pasting a Google Gemini API key: masked until the eye button shows it (owner, 1 November 2026). */
export function AiKeyInput({
	value,
	onChange,
	onEnter,
	id,
	ariaLabel = "Google Gemini API key",
	placeholder = "Paste a Google Gemini API key",
	invalid,
	autoFocus,
	disabled,
}: {
	value: string;
	onChange: (value: string) => void;
	onEnter?: () => void;
	id?: string;
	ariaLabel?: string;
	placeholder?: string;
	invalid?: boolean;
	autoFocus?: boolean;
	disabled?: boolean;
}) {
	const [shown, setShown] = useState(false);
	return (
		<div className="ai-key-input">
			<input
				id={id}
				className="input mono grow"
				type={shown ? "text" : "password"}
				autoComplete="off"
				spellCheck={false}
				placeholder={placeholder}
				aria-label={ariaLabel}
				aria-invalid={invalid || undefined}
				data-autofocus={autoFocus || undefined}
				value={value}
				disabled={disabled}
				onChange={(event) => onChange(event.target.value)}
				onKeyDown={(event) => {
					if (event.key === "Enter" && onEnter) {
						event.preventDefault();
						onEnter();
					}
				}}
			/>
			<IconButton label={shown ? "Hide the key" : "Show the key"} active={shown} aria-pressed={shown} onClick={() => setShown(!shown)} disabled={disabled}>
				{shown ? <EyeSlash size={16} /> : <Eye size={16} />}
			</IconButton>
		</div>
	);
}

/**
 * Asks for the AI key where AI is chosen without one (a handwriting box in the drawer, the Process
 * screen, Results): saves it as Settings does and closes, then ``onSaved`` continues what was asked.
 */
export function AiKeyDialog({
	open,
	onClose,
	onSaved,
	title = "Add an AI key",
	description,
	children,
}: {
	open: boolean;
	onClose: () => void;
	onSaved?: (settings: GeminiSettings) => void;
	title?: string;
	description?: string;
	children?: ReactNode;
}) {
	const { platform, toast, refreshAi, setAiSettings } = useApp();
	const [key, setKey] = useState("");
	const [busy, setBusy] = useState(false);
	const [error, setError] = useState<string | null>(null);
	useEffect(() => {
		if (open) {
			setKey("");
			setError(null);
		}
	}, [open]);
	const ready = key.trim().length >= MIN_KEY_LENGTH;
	const save = async () => {
		if (busy || !ready) return;
		setBusy(true);
		setError(null);
		try {
			const settings = await saveGeminiApiKey(key.trim());
			setAiSettings(settings);
			refreshAi();
			setKey("");
			toast("success", "AI key saved securely");
			onClose();
			onSaved?.(settings);
		} catch (failure) {
			setError(errorMessage(failure));
		} finally {
			setBusy(false);
		}
	};
	return (
		<Dialog
			open={open}
			onClose={() => !busy && onClose()}
			title={title}
			description={description}
			dismissable={!busy}
			footer={
				<>
					<Button onClick={onClose} disabled={busy}>
						Not now
					</Button>
					<Button variant="primary" onClick={() => void save()} disabled={!ready} loading={busy}>
						Save key
					</Button>
				</>
			}
		>
			<div className="col gap-3">
				{children}
				<label className="field-label" htmlFor="ai-key-dialog">
					Google Gemini API key
				</label>
				<AiKeyInput id="ai-key-dialog" value={key} onChange={setKey} onEnter={() => void save()} invalid={Boolean(error)} autoFocus disabled={busy} />
				{error && <Notice tone="error">{error}</Notice>}
				<p className="xsmall muted">
					Stored securely in {keyStore(platform)}; CRATOR never shows a stored key. Requests are paid by the key&apos;s account. Change or remove it later in Settings.
				</p>
			</div>
		</Dialog>
	);
}
