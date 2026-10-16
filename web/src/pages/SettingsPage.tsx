import { useEffect, useState } from "react";
import { ArrowClockwise, FolderOpen, Key, Moon, Sun } from "@phosphor-icons/react";
import { getSystemPaths, removeGeminiApiKey, saveGeminiApiKey, type SystemCapabilities } from "../api/agent";
import { errorMessage } from "../api/http";
import { UpdateSettings } from "../components/Updater";
import { PrivacySettings } from "../components/Privacy";
import { LicenceSettings } from "../components/Licence";
import { getMeta, openUserTemplatesFolder, type MetaInfo } from "../api/platform";
import { FALLBACK_WORKERS, PERFORMANCE_OPTIONS, PROCESSING_DEFAULTS, performanceHelp, sameValue, useRestoreDefaults, workerCount } from "../components/defaults";
import { GuideLink } from "../guide/GuideLink";
import { AI_MAX_AT_ONCE, AI_MAX_PER_MINUTE, AI_SECONDS_PER_REQUEST, perMinute } from "../lib/aiRate";
import { handwritingOptions } from "../lib/handwriting";
import { formatNumber, useApp, type Theme } from "../lib/store";
import { BubbleCheck, Button, DefaultsButton, Field, Notice, NumberStepper, Panel, Segmented, useConfirm } from "../ui";

/** The theme CRATOR starts with when none was chosen: the system's (see initialTheme in lib/store.tsx). */
function systemTheme(): Theme {
	return window.matchMedia?.("(prefers-color-scheme: dark)").matches ? "dark" : "light";
}

const SOURCE_TEXT: Record<string, string> = {
	environment: "Environment variable (GEMINI_API_KEY or GOOGLE_API_KEY)",
	config_file: "gemini_config.json",
	macos_keychain: "macOS Keychain",
	windows_credential: "Windows Credential Manager",
	none: "Not set up",
};

export function SettingsPage() {
	const { theme, setTheme, prefs, setPrefs, toast, platform, ai, refreshAi, setAiSettings } = useApp();
	const confirm = useConfirm();
	const [meta, setMeta] = useState<MetaInfo | null>(null);
	const [caps, setCaps] = useState<SystemCapabilities | null>(null);
	const [key, setKey] = useState("");
	const [busy, setBusy] = useState(false);
	const gemini = ai.settings;
	const configured = ai.configured;

	useEffect(() => {
		refreshAi();
		getMeta().then(setMeta).catch(() => void 0);
		getSystemPaths(false, false).then(setCaps).catch(() => void 0);
	}, []); // eslint-disable-line react-hooks/exhaustive-deps

	const save = async () => {
		setBusy(true);
		try {
			setAiSettings(await saveGeminiApiKey(key.trim()));
			setKey("");
			toast("success", "AI key saved securely");
			refreshAi();
		} catch (error) {
			toast("error", "Key not saved", errorMessage(error));
		} finally {
			setBusy(false);
		}
	};

	const remove = async () => {
		const ok = await confirm({ title: "Remove the stored AI key?", body: "The boxes set to AI are then read offline on this computer, or left blank when they hold several values, until a key is added again.", confirmLabel: "Remove key", danger: true });
		if (!ok) return;
		setBusy(true);
		try {
			setAiSettings(await removeGeminiApiKey());
			toast("success", "AI key removed");
			refreshAi();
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
	const recommendedWorkers = Math.min(maxWorkers, caps?.recommended_omr_threads ?? FALLBACK_WORKERS);
	const workers = workerCount(prefs.workersMode, prefs.workers, recommendedWorkers, maxWorkers);
	const handwriting = prefs.handwriting;
	const processingIsDefault = sameValue(prefs.formats, PROCESSING_DEFAULTS.formats) && prefs.workersMode === PROCESSING_DEFAULTS.workersMode && handwriting === PROCESSING_DEFAULTS.handwriting;
	const restoreProcessing = () => {
		const previous = { formats: prefs.formats, handwriting: prefs.handwriting, workersMode: prefs.workersMode, workers: prefs.workers };
		restoreDefaults(
			() => setPrefs({ formats: [...PROCESSING_DEFAULTS.formats], handwriting: PROCESSING_DEFAULTS.handwriting, workersMode: PROCESSING_DEFAULTS.workersMode, workers: PROCESSING_DEFAULTS.workers }),
			() => setPrefs(previous),
		);
	};
	const restoreAi = () => {
		const previous = prefs.infoThreads;
		restoreDefaults(
			() => setPrefs({ infoThreads: PROCESSING_DEFAULTS.infoThreads }),
			() => setPrefs({ infoThreads: previous }),
		);
	};
	const chooseWorkersMode = (mode: typeof prefs.workersMode) => {
		setPrefs(mode === "custom" && prefs.workers === null ? { workersMode: mode, workers } : { workersMode: mode });
	};

	const keyFile = gemini?.configPath ?? "gemini_config.json in the CRATOR_Files folder";
	const checkAgain = (
		<Button size="sm" icon={<ArrowClockwise size={14} />} onClick={refreshAi}>
			Check again
		</Button>
	);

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

				<LicenceSettings />
				<PrivacySettings />
				<UpdateSettings />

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

				<Panel title="Processing defaults" actions={<DefaultsButton onClick={restoreProcessing} isDefault={processingIsDefault} what="the result files, handwriting and processing performance" />}>
					<div className="col gap-4">
						<Field label="Result files">
							<div className="row wrap gap-6">
								<BubbleCheck square checked label="CSV" onChange={() => void 0} disabled />
								<BubbleCheck square checked={prefs.formats.includes("xlsx")} label="Excel (.xlsx)" onChange={(on) => toggleFormat("xlsx", on)} />
								<BubbleCheck square checked={prefs.formats.includes("accdb")} label="Access (.accdb)" onChange={(on) => toggleFormat("accdb", on)} />
							</div>
						</Field>
						<Field
							label="Handwriting"
							help={`For templates with handwriting boxes, as on the Process screen. Each box is read the way it is set in the template; Offline only stops a run from using AI.${configured ? "" : " Until AI is set up below, the boxes set to AI are read offline, or stay blank when they hold several values."}`}
						>
							<Segmented ariaLabel="Handwriting" value={handwriting} onChange={(value) => setPrefs({ handwriting: value })} options={handwritingOptions(null, configured)} />
						</Field>
						<Field
							label="Processing performance"
							help={performanceHelp(prefs.workersMode, workers, maxWorkers, { settings: true })}
						>
							<div className="row wrap gap-3">
								<Segmented ariaLabel="Processing performance" value={prefs.workersMode} onChange={chooseWorkersMode} options={PERFORMANCE_OPTIONS} />
								{prefs.workersMode === "custom" && <NumberStepper value={workers} onChange={(value) => setPrefs({ workers: value })} min={1} max={maxWorkers} ariaLabel="Workers" />}
							</div>
						</Field>
					</div>
				</Panel>

				<Panel
					title={
						<div className="row gap-2">
							<h2>AI handwriting (optional)</h2>
							<GuideLink id="settings-gemini" title="Set up AI (optional)" />
						</div>
					}
					actions={configured ? <DefaultsButton onClick={restoreAi} isDefault={prefs.infoThreads === PROCESSING_DEFAULTS.infoThreads} what="the AI settings" /> : undefined}
				>
					{!ai.loaded ? (
						<div className="skeleton" style={{ height: 96 }} />
					) : configured ? (
						<div className="col gap-4">
							<div className="row wrap gap-3">
								<span className="badge ok">
									<Key size={12} /> AI is set up
								</span>
								<span className="small secondary-text">
									Google Gemini, model <span className="mono">{gemini?.model}</span>
								</span>
							</div>
							<Field
								label="AI requests at once"
								help={`How many sheets' handwriting is sent to AI at the same time (1 to ${formatNumber(AI_MAX_AT_ONCE)}). ${formatNumber(prefs.infoThreads)} at once is about ${formatNumber(perMinute(prefs.infoThreads))} requests a minute (an answer takes about ${AI_SECONDS_PER_REQUEST} seconds); each reading sends at most ${formatNumber(AI_MAX_PER_MINUTE)} a minute. Set it within your AI key's limit. Network only: it does not use workers.`}
							>
								<NumberStepper value={prefs.infoThreads} onChange={(value) => setPrefs({ infoThreads: value })} min={1} max={AI_MAX_AT_ONCE} ariaLabel="AI requests at once" />
							</Field>
							{platform === "macos" ? (
								<>
									<Field label="Replace key" help={gemini?.source === "environment" ? "CRATOR uses the key in the GEMINI_API_KEY (or GOOGLE_API_KEY) environment variable, which always comes first: a key saved here is used only after that variable is removed and CRATOR is restarted." : "Stored in your login Keychain. CRATOR never shows a stored key."}>
										<div className="row">
											<input className="input mono grow" type="password" autoComplete="off" placeholder="Paste a new Google Gemini API key" aria-label="New Google Gemini API key" value={key} onChange={(event) => setKey(event.target.value)} />
											<Button variant="primary" onClick={save} loading={busy} disabled={key.trim().length < 16}>
												Save
											</Button>
										</div>
									</Field>
									{gemini?.source === "macos_keychain" && (
										<div>
											<Button variant="danger" onClick={remove} disabled={busy}>
												Remove stored key
											</Button>
										</div>
									)}
								</>
							) : (
								<Notice tone="info" action={checkAgain}>
									{gemini?.source === "environment" ? (
										<>This computer has a GEMINI_API_KEY (or GOOGLE_API_KEY) environment variable, and CRATOR uses that key. To use the key file instead, remove the variable and restart CRATOR.</>
									) : gemini?.source === "windows_credential" ? (
										<>The key is stored in Windows Credential Manager.</>
									) : (
										<>
											CRATOR reads the key from this file each time it reads handwriting:
											<code className="mono break-anywhere" style={{ display: "block", margin: "6px 0" }}>{keyFile}</code>
											To change the key, replace it in the file; to stop using AI, remove it. There is no need to restart.
										</>
									)}
								</Notice>
							)}
							{platform !== "macos" && gemini?.source === "windows_credential" && (
								<div>
									<Button variant="danger" onClick={remove} disabled={busy}>
										Remove stored key
									</Button>
								</div>
							)}
							<p className="xsmall muted">
								Key from: {SOURCE_TEXT[gemini?.source ?? "none"] ?? gemini?.source}. Only the handwriting boxes set to AI are sent to AI, never the whole page. Boxes set to Offline, bubbles, barcodes and ICR boxes are always read on this computer.
							</p>
						</div>
					) : (
						<div className="col gap-4">
							<p className="small secondary-text text-pretty">
								Without an AI key, handwriting is read offline on this computer: boxes set to AI that hold one value are read offline, and boxes that hold several values stay blank. Add an AI key to read the boxes set to AI with AI: more accurate on messy writing, and it reads boxes that hold several values. Each sheet's boxes set to AI are then sent to Google Gemini.
							</p>
							{platform === "macos" ? (
								<Field label="Add key" help="A Google Gemini API key. Stored in your login Keychain; CRATOR never shows a stored key.">
									<div className="row">
										<input className="input mono grow" type="password" autoComplete="off" placeholder="Paste a Google Gemini API key" aria-label="Google Gemini API key" value={key} onChange={(event) => setKey(event.target.value)} />
										<Button variant="primary" onClick={save} loading={busy} disabled={key.trim().length < 16}>
											Save
										</Button>
									</div>
								</Field>
							) : (
								<Notice tone="info" action={checkAgain}>
									To add a Google Gemini API key, save it in this file:
									<code className="mono break-anywhere" style={{ display: "block", margin: "6px 0" }}>{keyFile}</code>
									as <code className="mono">{'{"gemini_api_key": "your-key"}'}</code>. CRATOR reads the file each time it reads handwriting; there is no need to restart.
								</Notice>
							)}
							<p className="xsmall muted">Only the handwriting boxes set to AI are sent, never the whole page. Google may charge the key's account for each request (one per sheet with boxes set to AI).</p>
						</div>
					)}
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
