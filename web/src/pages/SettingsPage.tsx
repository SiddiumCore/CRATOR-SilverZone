import { useEffect, useState } from "react";
import { FolderOpen, Key, Moon, Sun } from "@phosphor-icons/react";
import { getSystemPaths, removeGeminiApiKey, saveGeminiApiKey, type SystemCapabilities } from "../api/agent";
import { errorMessage } from "../api/http";
import { AiKeyInput, keyStore, MIN_KEY_LENGTH } from "../components/AiKey";
import { UpdateSettings } from "../components/Updater";
import { PrivacySettings } from "../components/Privacy";
import { LicenceSettings } from "../components/Licence";
import { getMeta, openUserTemplatesFolder, type MetaInfo } from "../api/platform";
import { FALLBACK_WORKERS, PERFORMANCE_OPTIONS, PROCESSING_DEFAULTS, performanceHelp, sameValue, useRestoreDefaults, workerCount } from "../components/defaults";
import { GuideLink } from "../guide/GuideLink";
import { AI_MAX_AT_ONCE, AI_MAX_PER_MINUTE, AI_SECONDS_PER_REQUEST, perMinute } from "../lib/aiRate";
import { handwritingOptions } from "../lib/handwriting";
import { CARD_OPTIONS } from "../lib/handwritingCard";
import { GraphicsCardPanel } from "../components/GraphicsCard";
import { READ_ONCE_OPTIONS } from "../lib/printedReadOnce";
import { formatNumber, useApp, type Theme } from "../lib/store";
import { BubbleCheck, Button, DefaultsButton, Field, NumberStepper, Panel, Segmented, useConfirm } from "../ui";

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
		const ok = await confirm({ title: "Remove the stored AI key?", body: "The boxes set to AI are then read offline on this computer, or left blank when they hold several values without a box for each, until a key is added again.", confirmLabel: "Remove key", danger: true });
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
	const processingIsDefault = sameValue(prefs.formats, PROCESSING_DEFAULTS.formats) && prefs.workersMode === PROCESSING_DEFAULTS.workersMode && handwriting === PROCESSING_DEFAULTS.handwriting && prefs.handwritingCard === PROCESSING_DEFAULTS.handwritingCard && prefs.printedReadOnce === PROCESSING_DEFAULTS.printedReadOnce;
	const restoreProcessing = () => {
		const previous = { formats: prefs.formats, handwriting: prefs.handwriting, handwritingCard: prefs.handwritingCard, printedReadOnce: prefs.printedReadOnce, workersMode: prefs.workersMode, workers: prefs.workers };
		restoreDefaults(
			() => setPrefs({ formats: [...PROCESSING_DEFAULTS.formats], handwriting: PROCESSING_DEFAULTS.handwriting, handwritingCard: PROCESSING_DEFAULTS.handwritingCard, printedReadOnce: PROCESSING_DEFAULTS.printedReadOnce, workersMode: PROCESSING_DEFAULTS.workersMode, workers: PROCESSING_DEFAULTS.workers }),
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
	const replaceHelp =
		gemini?.source === "environment"
			? "CRATOR uses the key in the GEMINI_API_KEY (or GOOGLE_API_KEY) environment variable, which always comes first: a key saved here is used only after that variable is removed and CRATOR is restarted."
			: gemini?.source === "config_file"
				? `CRATOR uses the key in ${keyFile}. A key saved here replaces it (when both are set, the one saved last is used) and is stored securely in ${keyStore(platform)}.`
				: `Stored securely in ${keyStore(platform)}; CRATOR never shows a stored key. The eye button shows what you pasted.`;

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
							help={`For templates with handwriting boxes, as on the Process screen. Each box is read the way it is set in the template; Offline only stops a run from using AI.${configured ? "" : " Until AI is set up below, the boxes set to AI are read offline, or stay blank when they hold several values without a box for each."}`}
						>
							<Segmented ariaLabel="Handwriting" value={handwriting} onChange={(value) => setPrefs({ handwriting: value })} options={handwritingOptions(null, configured)} />
						</Field>
						<Field
							label="Read handwriting on the graphics card"
							help="Automatic reads offline handwriting on this computer's graphics card when it has one CRATOR can use, and on the processor otherwise; the Process screen says which. CRATOR checks the card against the processor all the time and reads a value close to a decision again on the processor; the Guide says what the checks cannot rule out. Off keeps the card out of the reading."
						>
							<Segmented ariaLabel="Read handwriting on the graphics card" value={prefs.handwritingCard} onChange={(value) => setPrefs({ handwritingCard: value })} options={CARD_OPTIONS} />
						</Field>
						<GraphicsCardPanel choice={prefs.handwritingCard} />
						<Field
							label="Printed values read once"
							help="For printed details ticked “The same print on many sheets: read it once” in their template (a subject, a class): reading once is faster. The value given to a sheet is the reading of that print, learned from several sheets, used wherever the box shows exactly that print with nothing written on it; so now and then a sheet gets back a space or a letter its own reading would have missed. Anything written on the print is read from that sheet itself. Off reads every value on every sheet."
						>
							<Segmented ariaLabel="Printed values read once" value={prefs.printedReadOnce} onChange={(value) => setPrefs({ printedReadOnce: value })} options={READ_ONCE_OPTIONS} />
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
							<Field label="Replace key" help={replaceHelp}>
								<div className="row">
									<AiKeyInput value={key} onChange={setKey} onEnter={() => void save()} ariaLabel="New Google Gemini API key" placeholder="Paste a new Google Gemini API key" disabled={busy} />
									<Button variant="primary" onClick={save} loading={busy} disabled={key.trim().length < MIN_KEY_LENGTH}>
										Save
									</Button>
								</div>
							</Field>
							{(gemini?.source === "windows_credential" || gemini?.source === "macos_keychain") && (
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
								Without an AI key, handwriting is read offline on this computer: boxes set to AI that hold one value or have a box for each value are read offline, and the other boxes that hold several values stay blank. Add an AI key to read the boxes set to AI with AI: more accurate on messy writing, and it reads boxes that hold several values. Each sheet's boxes set to AI are then sent to Google Gemini.
							</p>
							<Field label="Add key" help={`A Google Gemini API key. Stored securely in ${keyStore(platform)}; CRATOR never shows a stored key. The eye button shows what you pasted.`}>
								<div className="row">
									<AiKeyInput value={key} onChange={setKey} onEnter={() => void save()} disabled={busy} />
									<Button variant="primary" onClick={save} loading={busy} disabled={key.trim().length < MIN_KEY_LENGTH}>
										Save
									</Button>
								</div>
							</Field>
							{platform !== "macos" && (
								<p className="xsmall muted break-anywhere">
									A key can also be kept in <span className="mono">{keyFile}</span> as <span className="mono">{'{"gemini_api_key": "your-key"}'}</span>; when both are set, the one saved last is used.{" "}
									<button type="button" className="link-button" onClick={refreshAi}>
										Check again
									</button>
								</p>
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
