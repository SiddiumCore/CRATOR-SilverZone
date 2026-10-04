import { useEffect, useState } from "react";
import { FolderOpen, Key, Moon, Sun } from "@phosphor-icons/react";
import { getGeminiSettings, getSystemPaths, removeGeminiApiKey, saveGeminiApiKey, type GeminiSettings, type SystemCapabilities } from "../api/agent";
import { errorMessage } from "../api/http";
import { getMeta, openUserTemplatesFolder, type MetaInfo } from "../api/platform";
import { FALLBACK_WORKERS, PROCESSING_DEFAULTS, sameValue, useRestoreDefaults } from "../components/defaults";
import { GuideLink } from "../guide/GuideLink";
import { useApp, type Theme } from "../lib/store";
import { BubbleCheck, Button, DefaultsButton, Field, Notice, NumberStepper, Panel, Segmented, useConfirm } from "../ui";

/** The theme CRATOR starts with when none was chosen: the system's (see initialTheme in lib/store.tsx). */
function systemTheme(): Theme {
	return window.matchMedia?.("(prefers-color-scheme: dark)").matches ? "dark" : "light";
}

const SOURCE_TEXT: Record<string, string> = {
	environment: "Environment variable",
	config_file: "gemini_config.json",
	macos_keychain: "macOS Keychain",
	windows_credential: "Windows Credential Manager",
	none: "Not configured",
};

export function SettingsPage() {
	const { theme, setTheme, prefs, setPrefs, toast, platform } = useApp();
	const confirm = useConfirm();
	const [gemini, setGemini] = useState<GeminiSettings | null>(null);
	const [meta, setMeta] = useState<MetaInfo | null>(null);
	const [caps, setCaps] = useState<SystemCapabilities | null>(null);
	const [key, setKey] = useState("");
	const [busy, setBusy] = useState(false);

	useEffect(() => {
		getGeminiSettings().then(setGemini).catch(() => setGemini(null));
		getMeta().then(setMeta).catch(() => void 0);
		getSystemPaths(false, false).then(setCaps).catch(() => void 0);
	}, []);

	const save = async () => {
		setBusy(true);
		try {
			setGemini(await saveGeminiApiKey(key.trim()));
			setKey("");
			toast("success", "Gemini key saved securely");
		} catch (error) {
			toast("error", "Key not saved", errorMessage(error));
		} finally {
			setBusy(false);
		}
	};

	const remove = async () => {
		const ok = await confirm({ title: "Remove the stored Gemini key?", body: "Handwriting reading with Gemini stops working until a key is added again.", confirmLabel: "Remove key", danger: true });
		if (!ok) return;
		setBusy(true);
		try {
			setGemini(await removeGeminiApiKey());
			toast("success", "Gemini key removed");
		} catch (error) {
			toast("error", "Key not removed", errorMessage(error));
		} finally {
			setBusy(false);
		}
	};

	const toggleFormat = (format: string, on: boolean) => {
		const next = new Set(prefs.formats);
		if (on) next.add(format);
		else next.delete(format);
		next.add("csv");
		setPrefs({ formats: ["csv", "xlsx", "accdb"].filter((item) => next.has(item)) });
	};

	// "Use defaults" per section.
	const restoreDefaults = useRestoreDefaults();
	const defaultTheme = systemTheme();
	const restoreAppearance = () => {
		const previous = theme;
		restoreDefaults(
			() => setTheme(defaultTheme),
			() => setTheme(previous),
		);
	};
	const maxWorkers = caps?.max_omr_threads ?? 64;
	const workers = Math.min(maxWorkers, prefs.workers ?? caps?.recommended_omr_threads ?? FALLBACK_WORKERS);
	const defaultWorkers = Math.min(maxWorkers, caps?.recommended_omr_threads ?? FALLBACK_WORKERS);
	const processingIsDefault = sameValue(prefs.formats, PROCESSING_DEFAULTS.formats) && workers === defaultWorkers && prefs.infoThreads === PROCESSING_DEFAULTS.infoThreads;
	const restoreProcessing = () => {
		const previous = { formats: prefs.formats, workers: prefs.workers, infoThreads: prefs.infoThreads };
		restoreDefaults(
			() => setPrefs({ formats: [...PROCESSING_DEFAULTS.formats], workers: PROCESSING_DEFAULTS.workers, infoThreads: PROCESSING_DEFAULTS.infoThreads }),
			() => setPrefs(previous),
		);
	};

	return (
		<div className="page">
			<div className="page-inner narrow">
				<div className="page-head">
					<div>
						<div className="page-title">
							<h1>Settings</h1>
							<GuideLink id="settings" title="Settings" size="md" />
						</div>
						<p className="lede">Preferences are stored on this computer.</p>
					</div>
				</div>

				<Panel title="Appearance" actions={<DefaultsButton onClick={restoreAppearance} isDefault={theme === defaultTheme} what="the appearance settings" />}>
					<Segmented
						value={theme}
						onChange={setTheme}
						ariaLabel="Theme"
						options={[
							{ value: "light", label: "Light", icon: <Sun size={14} /> },
							{ value: "dark", label: "Dark", icon: <Moon size={14} /> },
						]}
					/>
				</Panel>

				<Panel title="Processing defaults" actions={<DefaultsButton onClick={restoreProcessing} isDefault={processingIsDefault} what="the result files, workers and Gemini requests" />}>
					<div className="col gap-4">
						<Field label="Result files">
							<div className="row wrap gap-6">
								<BubbleCheck square checked label="CSV" onChange={() => void 0} disabled />
								<BubbleCheck square checked={prefs.formats.includes("xlsx")} label="Excel (.xlsx)" onChange={(on) => toggleFormat("xlsx", on)} />
								<BubbleCheck square checked={prefs.formats.includes("accdb")} label="Access (.accdb)" onChange={(on) => toggleFormat("accdb", on)} />
							</div>
						</Field>
						<div className="grid-2">
							<Field label="Workers" help={caps ? `${caps.logical_processors} logical processors; up to ${caps.max_omr_threads} workers after headroom for the system.` : undefined}>
								<NumberStepper value={workers} onChange={(value) => setPrefs({ workers: value })} min={1} max={maxWorkers} ariaLabel="Workers" />
							</Field>
							<Field label="Gemini requests at once" help="Network concurrency for handwriting; does not use OMR workers.">
								<NumberStepper value={prefs.infoThreads} onChange={(value) => setPrefs({ infoThreads: value })} min={1} max={16} ariaLabel="Gemini concurrency" />
							</Field>
						</div>
					</div>
				</Panel>

				<Panel title="Gemini handwriting" subtitle={gemini ? `Model ${gemini.model}` : undefined}>
					<div className="col gap-4">
						<div className="row gap-3">
							<span className={`badge ${gemini?.configured ? "ok" : "review"}`}>
								<Key size={12} /> {gemini?.configured ? "Key configured" : "No key"}
							</span>
							<span className="small muted">Source: {SOURCE_TEXT[gemini?.source ?? "none"] ?? gemini?.source}</span>
						</div>
						{platform === "macos" ? (
							<>
								<Field label={gemini?.configured ? "Replace key" : "Add key"} help="Stored in your login Keychain. CRATOR never shows a stored key.">
									<div className="row">
										<input className="input mono grow" type="password" autoComplete="off" placeholder="Paste a Gemini API key" value={key} onChange={(event) => setKey(event.target.value)} />
										<Button variant="primary" onClick={save} loading={busy} disabled={key.trim().length < 16}>
											Save
										</Button>
									</div>
								</Field>
								{gemini?.configured && gemini.source === "macos_keychain" && (
									<div>
										<Button variant="danger" onClick={remove} disabled={busy}>
											Remove stored key
										</Button>
									</div>
								)}
							</>
						) : (
							<Notice tone="info">
								On Windows, CRATOR reads the key from this file each time it reads handwriting:
								<code className="mono break-anywhere" style={{ display: "block", margin: "6px 0" }}>{gemini?.configPath ?? "gemini_config.json in the CRATOR_Files folder"}</code>
								To change the key, replace the file; there is no need to restart. (If this computer has a GEMINI_API_KEY setting, that key is used instead.)
							</Notice>
						)}
						<p className="xsmall muted">Only the handwriting zones of each sheet are sent to Gemini, never the whole page. Bubble reading, barcodes and boxed-digit ICR always run offline.</p>
					</div>
				</Panel>

				<Panel title="Templates">
					<div className="row between wrap gap-3">
						<p className="small secondary-text break-anywhere">Your templates are saved in {meta?.userTemplatesDir ?? "your user data folder"}, which application updates never change.</p>
						<Button icon={<FolderOpen size={15} />} onClick={() => openUserTemplatesFolder().catch((error) => toast("error", "Could not open folder", errorMessage(error)))}>
							Open folder
						</Button>
					</div>
				</Panel>
			</div>
		</div>
	);
}
