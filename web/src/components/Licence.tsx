import { useEffect, useMemo, useRef, useState, type ChangeEvent } from "react";
import qrcode from "qrcode-generator";
import { ApiError } from "../api/http";
import {
	acceptTerms, activateLicence, startDemo, deactivateLicence, loadLicenceFile, offlineRequest, refreshLicence, type OfflineRequest,
	type DemoContact,
} from "../api/licence";
import { formatLicenceKey, validLicenceKey } from "../lib/licenceKey";
import { navigate, useRoute } from "../lib/router";
import { formatDate, formatNumber, useApp } from "../lib/store";
import { Button, Dialog, Field, Panel, useConfirm } from "../ui";
import { LegalPage } from "./LegalPage";
import { openLegal, type LegalName } from "./Privacy";
import { termsAcceptance } from "../legal/content";
import "../styles/licence.css";

export const openLicenceSettings = () => navigate("settings", { section: "licence" });
const enterKey = () => window.dispatchEvent(new Event("crator-enter-key"));
const openOffline = () => window.dispatchEvent(new Event("crator-offline"));
const openTerms = () => window.dispatchEvent(new Event("crator-read-terms"));
const LICENCE_ERRORS: Record<string, string> = {
	release_first: "This licence is active on another PC. On that PC, open Settings → Licence → Move this licence to another PC, then activate here. If that PC no longer works, contact us.",
	no_seats: "This licence is active on another PC. On that PC, open Settings → Licence → Move this licence to another PC, then activate here. If that PC no longer works, contact us.",
	demo_busy: "Free demos are busy right now. Please try again later, or contact us.",
	demo_used_on_pc: "This PC has already used its free demo. Buy CRATOR or contact us if you need more time.",
	not_connected: "This copy of CRATOR is not connected to a licence server yet.",
	offline: "No internet — connect for a minute (a phone hotspot works) and try again.",
};
const licenceMessage = (error: unknown) => error instanceof ApiError && error.code
	? LICENCE_ERRORS[error.code] ?? error.message
	: error instanceof TypeError
		? "Could not reach CRATOR. Check your connection and try again."
		: "CRATOR could not complete this request. Try again in a minute.";
const demoMessage = (error: unknown) => error instanceof ApiError && error.code === "rate_limited"
	? "Too many demos were started from this network today. Please try again tomorrow, or contact us."
	: licenceMessage(error);

const REASONS: Record<string, string> = {
	tampered: "This copy of CRATOR has been changed or damaged. Download it again.",
	expired: "Connect to the internet and refresh your licence, or load a new licence file.",
	paused: "This licence is paused. Contact CRATOR support to start scanning again.",
	revoked: "This licence has been cancelled. Contact CRATOR support or use a different key.",
	wrong_pc: "This licence file belongs to another PC. Activate your key on this PC.",
	clock_behind: "Your PC's date looks wrong. Correct it, or connect to the internet once.",
	demo_ended: "This demo has ended. Buy CRATOR or enter a full licence key.",
	demo_used_up: "This demo has no scans left. Buy CRATOR or enter a full licence key.",
	update_not_covered: "This version of CRATOR needs an updates renewal. Your licence covers versions released "
		+ "until {date}. Install a covered version or renew your updates.",
	bad_lease: "The licence file could not be checked. Load it again or activate your key.",
};

function reasonText(reason: string | null, updatesUntil: number | null) {
	if (reason === "update_not_covered" && updatesUntil == null) {
		return "This version of CRATOR needs an updates plan. Your licence does not include paid updates. "
			+ "Install a covered version or contact CRATOR.";
	}
	const lastCoveredDay = updatesUntil == null ? null : (Math.floor((updatesUntil + 1) / 86400) - 1) * 86400;
	const date = lastCoveredDay == null
		? ""
		: new Date(lastCoveredDay * 1000).toLocaleDateString("en-IN", {
			day: "numeric", month: "long", year: "numeric", timeZone: "UTC",
		});
	return REASONS[reason ?? ""]?.replace("{date}", date);
}

function FileButton() {
	const input = useRef<HTMLInputElement>(null);
	const { refreshLicenceStatus, toast } = useApp();
	const [busy, setBusy] = useState(false);
	return <>
		<Button loading={busy} onClick={() => input.current?.click()}>Load a licence file</Button>
		<input ref={input} type="file" accept=".licence,.json,.cratorlic,application/json" hidden onChange={async (event) => {
			const file = event.target.files?.[0];
			event.target.value = "";
			if (!file) return;
			setBusy(true);
			try {
				await loadLicenceFile(file);
				toast("success", "Licence file loaded");
			} catch (error) {
				toast("error", "Licence file could not be loaded", licenceMessage(error));
			} finally {
				await refreshLicenceStatus();
				setBusy(false);
			}
		}} />
	</>;
}

function QrCode({ url }: { url: string }) {
	const qr = useMemo(() => {
		const code = qrcode(0, "M");
		code.addData(url);
		code.make();
		return code;
	}, [url]);
	const count = qr.getModuleCount();
	const cells = [];
	for (let row = 0; row < count; row++) {
		for (let col = 0; col < count; col++) {
			if (qr.isDark(row, col)) cells.push(`M${col + 4},${row + 4}h1v1h-1z`);
		}
	}
	return (
		<svg
			className="licence-qr"
			viewBox={`0 0 ${count + 8} ${count + 8}`}
			role="img"
			aria-label="Offline activation link"
			shapeRendering="crispEdges"
		>
			<rect width="100%" height="100%" fill="white" />
			<path d={cells.join("")} fill="black" />
		</svg>
	);
}

const EMPTY_CONTACT: DemoContact = { name: "", email: "", phone: "", gstin: "", billingName: "", billingAddress: "" };
// The same rules as the licence server (licensing/worker/src/contact.ts).
const EMAIL = /^[^\s@<>()",;:]+@[^\s@<>()",;:]+\.[^\s@<>()",;:]{2,}$/;
const PHONE = /^\+?[0-9][0-9 ()-]*[0-9]$/;
const GSTIN = /^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$/;

function cleanContact(contact: DemoContact): DemoContact {
	return {
		name: contact.name.trim(), email: contact.email.trim(), phone: contact.phone.trim(),
		gstin: contact.gstin.replace(/\s/g, "").toUpperCase(), billingName: contact.billingName.trim(),
		billingAddress: contact.billingAddress.trim(),
	};
}

function contactProblems(contact: DemoContact) {
	const digits = contact.phone.replace(/\D/g, "").length;
	return {
		email: contact.email && !EMAIL.test(contact.email) ? "Check the e-mail address." : null,
		phone: contact.phone && (!PHONE.test(contact.phone) || digits < 7 || digits > 15)
			? "Use digits only, with the country code if you like (+91 98765 43210)." : null,
		gstin: contact.gstin && !GSTIN.test(contact.gstin) ? "A GSTIN has 15 characters, like 07ABCDE1234F1Z5." : null,
	};
}

export function LicenceUI() {
	const { licence, refreshLicenceStatus, toast } = useApp();
	const [lookAround, setLookAround] = useState(false);
	const [institution, setInstitution] = useState("");
	const [contact, setContact] = useState<DemoContact>(EMPTY_CONTACT);
	const cleaned = cleanContact(contact);
	const problems = contactProblems(cleaned);
	const contactReady = cleaned.name.length >= 2 && !!cleaned.email && !!cleaned.phone
		&& !problems.email && !problems.phone && !problems.gstin;
	const contactField = (name: keyof DemoContact) => (event: ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) => {
		const value = name === "gstin" ? event.target.value.toUpperCase() : event.target.value;
		setContact((old) => ({ ...old, [name]: value }));
	};
	const [agreed, setAgreed] = useState(false);
	const [legal, setLegal] = useState<LegalName | null>(null);
	const [termsDismissed, setTermsDismissed] = useState(false);
	const [reAgreed, setReAgreed] = useState(false);
	const [reInstitution, setReInstitution] = useState("");
	useEffect(() => { setReInstitution(licence?.institution ?? ""); }, [licence?.institution]);
	useEffect(() => {
		const open = (event: Event) => setLegal((event as CustomEvent<LegalName>).detail);
		window.addEventListener("crator-legal", open);
		return () => window.removeEventListener("crator-legal", open);
	}, []);
	const [forceKey, setForceKey] = useState(false);
	const [key, setKey] = useState("");
	const [busy, setBusy] = useState(false);
	const [keyError, setKeyError] = useState<string | null>(null);
	const [demoError, setDemoError] = useState<string | null>(null);
	const [offline, setOffline] = useState(false);
	const [request, setRequest] = useState<OfflineRequest | null>(null);
	const [offlineKey, setOfflineKey] = useState("");
	const [offlineError, setOfflineError] = useState<string | null>(null);
	const storedKey = licence?.keyHint ? `CRTR-•••••-•••••-•••••-${licence.keyHint}` : "";
	const [blocked, setBlocked] = useState<string | null>(null);
	useEffect(() => {
		const enter = () => {
			setForceKey(true);
			setKeyError(null);
			setDemoError(null);
			setKey("");
			setAgreed(false);
			setInstitution("");
		};
		const noInternet = () => {
			setOffline(true);
			setInstitution(licence?.institution || institution);
			setAgreed(false);
			setRequest(null);
			setOfflineKey(key || storedKey);
			setOfflineError(null);
		};
		const block = (event: Event) => {
			setTermsDismissed(false);
			setBlocked((event as CustomEvent<string>).detail);
			void refreshLicenceStatus();
		};
		const readTerms = () => { setTermsDismissed(false); setBlocked(null); setReAgreed(false); };
		window.addEventListener("crator-enter-key", enter);
		window.addEventListener("crator-offline", noInternet);
		window.addEventListener("crator-licence-blocked", block);
		window.addEventListener("crator-read-terms", readTerms);
		return () => {
			window.removeEventListener("crator-enter-key", enter);
			window.removeEventListener("crator-offline", noInternet);
			window.removeEventListener("crator-licence-blocked", block);
			window.removeEventListener("crator-read-terms", readTerms);
		};
	}, [refreshLicenceStatus, key, storedKey, institution, licence?.institution]);
	const prepareOffline = async () => {
		if (!agreed || !institution.trim()) return;
		setBusy(true);
		setOfflineError(null);
		try {
			const useStored = !!storedKey && offlineKey === storedKey;
			if (!useStored && !(await validLicenceKey(offlineKey))) {
				setOfflineError("This key has a typo — please check it.");
				return;
			}
			setRequest(await offlineRequest(useStored ? undefined : offlineKey, termsAcceptance(institution)));
		} catch (err) {
			setOfflineError(licenceMessage(err));
		} finally {
			setBusy(false);
		}
	};
	const activate = async () => {
		if (!agreed || !institution.trim()) return;
		setBusy(true);
		setKeyError(null);
		try {
			if (!(await validLicenceKey(key))) {
				setKeyError("This key has a typo — please check it.");
				return;
			}
			await activateLicence(key, termsAcceptance(institution));
			setKey("");
			setForceKey(false);
			setLookAround(false);
			toast("success", "CRATOR is activated");
		} catch (err) {
			setKeyError(licenceMessage(err));
		} finally {
			await refreshLicenceStatus();
			setBusy(false);
		}
	};
	const beginDemo = async () => {
		if (busy || !agreed || !institution.trim() || !contactReady) return;
		setBusy(true);
		setDemoError(null);
		try {
			await startDemo(termsAcceptance(institution), cleaned);
			setKey("");
			setForceKey(false);
			setLookAround(false);
			toast("success", "Your free demo has started");
		} catch (err) {
			setDemoError(demoMessage(err));
		} finally {
			await refreshLicenceStatus();
			setBusy(false);
		}
	};
	if (!licence?.enforced) return null;
	const activation = forceKey || (licence.state === "unlicensed" && !lookAround);
	return <>
		<LegalPage name={legal} close={() => setLegal(null)} />
		<Dialog
			open={!!licence.termsRequired && !termsDismissed && !activation && !legal && !offline && !blocked}
			onClose={() => setTermsDismissed(true)} title="Please agree to the updated Terms">
			<div className="col gap-4">
				<p>Please read the current Terms of use and Privacy policy before scanning. Your existing results stay usable.</p>
				<Field label="School or institution name" htmlFor="re-institution">
					<input id="re-institution" className="input" maxLength={120} value={reInstitution}
						onChange={(event) => setReInstitution(event.target.value)} />
				</Field>
				<label className="row gap-3">
					<input type="checkbox" checked={reAgreed} onChange={(event) => setReAgreed(event.target.checked)} />
					<span>I have read and agree to the{" "}
						<button className="legal-link" onClick={() => openLegal("terms")}>Terms of use</button>
						{" "}and the <button className="legal-link" onClick={() => openLegal("privacy")}>Privacy policy</button></span>
				</label>
				<div className="row wrap gap-3">
					<Button variant="primary" loading={busy} disabled={!reAgreed || !reInstitution.trim()} onClick={async () => {
						setBusy(true);
						try {
							await acceptTerms(termsAcceptance(reInstitution));
							setReAgreed(false);
							await refreshLicenceStatus();
						} catch (err) {
							toast("error", "Agreement could not be saved", licenceMessage(err));
						} finally {
							setBusy(false);
						}
					}}>Agree and continue</Button>
					<Button onClick={() => { setBlocked(null); setLookAround(true); setTermsDismissed(true); navigate("results"); }}>
						Use existing results
					</Button>
				</div>
			</div>
		</Dialog>
		<Dialog
			open={activation && !offline && !blocked && !legal}
			onClose={() => {
				setLookAround(true);
				setForceKey(false);
			}}
			title={<div className="row gap-3"><img src="./logo.png" width="36" alt="CRATOR" />Start using CRATOR</div>}
		>
			<div className="col gap-4">
				<Field label="School or institution name" htmlFor="licence-institution">
					<input id="licence-institution" className="input" autoComplete="organization" maxLength={120}
						value={institution} onChange={(event) => setInstitution(event.target.value)} />
				</Field>
				<label className="row gap-3">
					<input type="checkbox" checked={agreed} onChange={(event) => setAgreed(event.target.checked)} />
					<span>I have read and agree to the{" "}
						<button className="legal-link" onClick={() => openLegal("terms")}>Terms of use</button>
						{" "}and the <button className="legal-link" onClick={() => openLegal("privacy")}>Privacy policy</button></span>
				</label>
				{(!agreed || !institution.trim()) && <p className="small muted">
					Enter your school name and agree to the Terms and Privacy policy to continue.
				</p>}
				<div className="col gap-3">
					<h3 className="field-label">Start your free demo</h3>
					<div className="grid-2">
						<Field label="Your name" htmlFor="demo-name">
							<input id="demo-name" className="input" autoComplete="name" maxLength={80}
								value={contact.name} onChange={contactField("name")} />
						</Field>
						<Field label="Mobile number" htmlFor="demo-phone" error={problems.phone}>
							<input id="demo-phone" className="input" type="tel" autoComplete="tel" maxLength={40}
								value={contact.phone} onChange={contactField("phone")} />
						</Field>
					</div>
					<Field label="E-mail" htmlFor="demo-email" error={problems.email}>
						<input id="demo-email" className="input" type="email" autoComplete="email" maxLength={254}
							value={contact.email} onChange={contactField("email")} />
					</Field>
					<details className="demo-billing">
						<summary>GST and billing details (optional)</summary>
						<div className="col gap-3">
							<Field label="GSTIN" htmlFor="demo-gstin" error={problems.gstin}>
								<input id="demo-gstin" className="input" autoComplete="off" spellCheck={false} maxLength={20}
									placeholder="07ABCDE1234F1Z5" value={contact.gstin} onChange={contactField("gstin")} />
							</Field>
							<Field label="Billing name" htmlFor="demo-billing-name">
								<input id="demo-billing-name" className="input" autoComplete="organization" maxLength={80}
									value={contact.billingName} onChange={contactField("billingName")} />
							</Field>
							<Field label="Billing address" htmlFor="demo-billing-address">
								<textarea id="demo-billing-address" className="textarea" autoComplete="street-address" rows={3}
									maxLength={300} value={contact.billingAddress} onChange={contactField("billingAddress")} />
							</Field>
						</div>
					</details>
					<p className="small muted">We use these details to help with your demo and, if you buy, for your invoice.{" "}
						<button className="legal-link" onClick={() => openLegal("privacy")}>Privacy policy</button></p>
					{!contactReady && <p className="small muted">Enter your name, mobile number and e-mail to start the free demo.</p>}
					<Button variant="primary" loading={busy} disabled={busy || !agreed || !institution.trim() || !contactReady}
						onClick={() => void beginDemo()}>Start free demo</Button>
					<p className="small muted">10,000 scans or 7 days, whichever comes first.
						One free demo per PC. Needs internet.</p>
					{demoError && <div className="field-error" role="alert">{demoError}</div>}
					<p className="small muted">The free demo sends daily usage statistics. They contain no student data.{" "}
						<button className="legal-link" onClick={() => openLegal("contact")}>
							Prefer a trial without them? Contact us
						</button>
					</p>
				</div>
				<div className="divider" role="separator" />
				<div className="col gap-3">
					<h3 className="field-label">Have a licence key?</h3>
					<Field label="Licence or demo key" htmlFor="licence-key" error={keyError}>
						<input
							id="licence-key"
							className="input"
							autoComplete="off"
							spellCheck={false}
							value={key}
							placeholder="CRTR-XXXXX-XXXXX-XXXXX-XXXXX"
							onChange={(event) => {
								setKey(formatLicenceKey(event.target.value));
								setKeyError(null);
							}}
							onKeyDown={(event) => { if (event.key === "Enter" && !busy) void activate(); }}
						/>
					</Field>
					<Button loading={busy} disabled={busy || !key || !agreed || !institution.trim()}
						onClick={() => void activate()}>Activate</Button>
				</div>
				<div className="row wrap gap-3">
					<Button onClick={openOffline}>No internet on this PC?</Button>
					<Button onClick={() => {
						setLookAround(true);
						setForceKey(false);
						setKey("");
					}}>
						Look around first
					</Button>
				</div>
				{licence.reason === "not_connected" && <p>This copy of CRATOR is not connected to a licence server yet.</p>}
				<p className="small muted">Your scanned sheets and results never leave this PC.</p>
			</div>
		</Dialog>
		<Dialog open={offline && !legal} onClose={() => setOffline(false)} title="This PC has no internet">
			{!request ? (
				<div className="col gap-4">
					<Field label="Licence key" htmlFor="offline-licence-key" error={offlineError}>
						<input
							id="offline-licence-key"
							className="input"
							autoComplete="off"
							spellCheck={false}
							value={offlineKey}
							placeholder="CRTR-XXXXX-XXXXX-XXXXX-XXXXX"
							onFocus={(event) => { if (offlineKey === storedKey) event.target.select(); }}
							onChange={(event) => {
								setOfflineKey(formatLicenceKey(event.target.value));
								setOfflineError(null);
							}}
							onKeyDown={(event) => { if (event.key === "Enter" && !busy) void prepareOffline(); }}
						/>
					</Field>
					<Field label="School or institution name" htmlFor="offline-institution">
						<input id="offline-institution" className="input" maxLength={120} value={institution}
							onChange={(event) => setInstitution(event.target.value)} />
					</Field>
					<label className="row gap-3">
						<input type="checkbox" checked={agreed} onChange={(event) => setAgreed(event.target.checked)} />
						<span>I have read and agree to the{" "}
							<button className="legal-link" onClick={() => openLegal("terms")}>Terms of use</button>
							{" "}and the <button className="legal-link" onClick={() => openLegal("privacy")}>Privacy policy</button>
						</span>
					</label>
					<Button variant="primary" loading={busy} disabled={!offlineKey || !agreed || !institution.trim()}
						onClick={() => void prepareOffline()}>
						Create activation link
					</Button>
				</div>
			) : !request.available || !request.url ? (
				<p>Offline activation is not available yet.</p>
			) : (
				<div className="col gap-4">
					<ol>
						<li>Scan this code with a phone that has internet.</li>
						<li>Download the licence file and copy it to this PC with a pen drive.</li>
						<li>Load the licence file below to activate CRATOR.</li>
					</ol>
					<QrCode url={request.url} />
					<Field label="Activation link"><textarea className="input licence-link" readOnly value={request.url} rows={3} /></Field>
					<Button onClick={() => void navigator.clipboard.writeText(request.url!)
						.then(() => toast("success", "Activation link copied"))
						.catch(() => toast("info", "Select the activation link and copy it."))}>
						Copy link
					</Button>
					<p className="small muted">Offline activation is for full licences. Demos need internet.</p>
					<FileButton />
				</div>
			)}
		</Dialog>
		<Dialog
			open={!!blocked}
			onClose={() => setBlocked(null)}
			title="Scanning is unavailable"
			footer={
				<Button onClick={() => {
					setBlocked(null);
					setLookAround(true);
					setForceKey(false);
					openLicenceSettings();
				}}>
					Open licence settings
				</Button>
			}
		>
			<p>{blocked}</p>
		</Dialog>
	</>;
}

export function LicenceBanner() {
	const { licence } = useApp();
	if (!licence?.enforced) return null;
	let text = "";
	let action = <Button size="sm" onClick={openLicenceSettings}>Open licence settings</Button>;
	if (licence.state === "unlicensed") {
		text = "Not activated";
		action = <Button size="sm" onClick={enterKey}>Start using CRATOR</Button>;
	}
	else if (licence.state === "readonly") {
		text = reasonText(licence.reason, licence.updatesUntil) ?? "Open licence settings to start scanning again.";
		if (licence.reason === "tampered" && licence.siteBase) {
			action = <a className="btn sm" href={licence.siteBase} target="_blank" rel="noreferrer">Download CRATOR</a>;
		}
	}
	else if (licence.termsRequired) {
		text = "Please agree to the current Terms before scanning. Your existing results stay usable.";
		action = <Button size="sm" onClick={openTerms}>Read and agree</Button>;
	}
	else if (licence.type === "demo" && licence.renewDue && licence.checkedAt >= licence.renewDue) {
		text = "Connect to the internet for a minute so CRATOR can renew its licence";
	}
	else if (licence.state === "demo" && licence.demo) {
		const days = Math.max(0, Math.ceil((licence.demo.endsAt - licence.checkedAt) / 86400));
		text = `Demo · ${formatNumber(licence.demo.scansLeft)} scans · ${days} ${days === 1 ? "day" : "days"} left`;
		action = licence.siteBase
			? <a className="btn sm" href={licence.siteBase} target="_blank" rel="noreferrer">Buy CRATOR</a>
			: <Button size="sm" onClick={openLicenceSettings}>Buy CRATOR</Button>;
	}
	return text ? <div className="licence-banner" role="status"><span>{text}</span>{action}</div> : null;
}

export function LicenceSettings() {
	const { licence, refreshLicenceStatus, toast } = useApp();
	const [busy, setBusy] = useState(false);
	const confirm = useConfirm();
	const route = useRoute();
	const section = useRef<HTMLDivElement>(null);
	useEffect(() => {
		if (route.query.get("section") === "licence") section.current?.scrollIntoView({ behavior: "smooth" });
	}, [route, licence]);
	const action = async (move = false) => {
		if (move && !(await confirm({
			title: "Move this licence to another PC",
			body: "This needs the internet once. CRATOR on this PC will stop scanning. You can then activate it on the new PC. "
				+ `PCs used / allowed: ${licence?.pcsUsed ?? "—"} / ${licence?.seats ?? "—"}. `
				+ `Moves left this year: ${licence?.movesLeft ?? "—"}.`,
			confirmLabel: "Stop scanning on this PC",
			danger: true,
		}))) return;
		setBusy(true);
		try {
			await (move ? deactivateLicence() : refreshLicence());
			toast("success", move ? "You can now activate this key on the new PC." : "Licence checked");
		} catch (err) {
			toast("error", "Licence could not be changed", licenceMessage(err));
		} finally {
			await refreshLicenceStatus();
			setBusy(false);
		}
	};
	const names = {
		dev: "Development build", checking: "Checking your licence…", unlicensed: "Not activated",
		licensed: "Activated", demo: "Demo", readonly: "Read-only",
	};
	return <div ref={section} id="licence-settings"><Panel title="Licence">
		{!licence ? <p>Checking your licence…</p> : !licence.enforced
			? <p className="small muted">Development build</p>
			: <div className="col gap-4">
			<dl className="licence-details">
				<dt>State</dt><dd>{names[licence.state]}</dd>
				<dt>Licensed to</dt><dd>{licence.licensee ?? "Not activated"}</dd>
				<dt>Type</dt><dd>{licence.type === "demo" ? "Demo" : licence.type === "paid" ? "Full licence" : "—"}</dd>
				<dt>PCs used / allowed</dt><dd>{licence.pcsUsed ?? "—"} / {licence.seats ?? "—"}</dd>
				<dt>
					{licence.type === "demo" ? "Demo ends on"
						: "Works without internet"}
				</dt>
				<dd>{licence.type === "paid" ? (licence.validUntil == null ? "Always" : formatDate(licence.validUntil))
					: formatDate(licence.demo?.endsAt)}</dd>
				{licence.validUntil && <><dt>Licence ends on</dt><dd>{formatDate(licence.validUntil)}</dd></>}
				<dt>Moves left this year</dt><dd>{licence.movesLeft ?? "—"}</dd>
				<dt>Updates included until</dt><dd>{formatDate(licence.updatesUntil)}</dd>
				<dt>Offline licence file</dt><dd>{licence.offline ? "In use" : "Not in use"}</dd>
				{licence.keyHint && <><dt>Key ending</dt><dd>{licence.keyHint}</dd></>}
			</dl>
			{licence.reason && <p>{reasonText(licence.reason, licence.updatesUntil) ?? (licence.reason === "not_connected"
				? "This copy of CRATOR is not connected to a licence server yet."
				: "Enter your licence or demo key to start scanning.")}</p>}
			<div className="row wrap gap-3">
				{licence.termsRequired && <Button onClick={openTerms}>Read and agree to the Terms</Button>}
				<Button loading={busy} onClick={() => void action()}>Refresh now</Button>
				<Button disabled={licence.type !== "paid" || (!licence.keyHint && !licence.offline) || busy} onClick={() => void action(true)}>
					Move this licence to another PC
				</Button>
				<FileButton />
				<Button onClick={openOffline}>This PC has no internet</Button>
				<Button onClick={enterKey}>Use a different key</Button>
			</div>
			{!licence.siteBase && (
				<p className="small muted">
					The CRATOR website is not available yet. Contact CRATOR support to buy a full licence.
				</p>
			)}
			{licence.type === "paid" && <p className="small muted">Moving this licence needs the internet once on this PC. Release it here, then activate on the new PC.</p>}
		</div>}
	</Panel></div>;
}
