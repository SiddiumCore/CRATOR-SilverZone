import { useEffect, useRef, useState } from "react";
import { getUsage, setUsage, usagePreview, type UsageSetting } from "../api/usage";
import { useRoute } from "../lib/router";
import { useApp } from "../lib/store";
import { Button, Dialog, Panel } from "../ui";

export type LegalName = "privacy" | "terms" | "refund" | "contact" | "open-source";
export const openLegal = (name: LegalName) => window.dispatchEvent(new CustomEvent("crator-legal", { detail: name }));

export function PrivacySettings() {
  const { licence, toast } = useApp();
  const [setting, setSetting] = useState<UsageSetting | null>(null);
  const [busy, setBusy] = useState(false);
  const [json, setJson] = useState<string | null>(null);
  const section = useRef<HTMLDivElement>(null);
  const route = useRoute();
  useEffect(() => {
    if (licence?.enforced) void getUsage().then(setSetting).catch(() => void 0);
  }, [licence?.enforced, licence?.type]);
  useEffect(() => {
    if (route.query.get("section") === "privacy") section.current?.scrollIntoView();
  }, [route, licence?.enforced]);
  if (!licence?.enforced) return <Panel title="Legal information">
    <Button variant="ghost" onClick={() => openLegal("open-source")}>Open-source licences</Button>
  </Panel>;
  const change = async (enabled: boolean) => {
    setBusy(true);
    try {
      setSetting(await setUsage(enabled));
    } catch {
      toast("error", "The statistics setting could not be changed. Try again.");
    } finally {
      setBusy(false);
    }
  };
  return <div ref={section} id="privacy-settings">
    <Panel title="Privacy and data">
      <div className="col gap-4">
        <p><strong>Your sheets, student details, results and templates stay on this PC.</strong></p>
        <div className="small secondary-text">
          <p>What CRATOR sends, and when:</p>
          <ul>
            <li>Licence checks: your key, a random installation ID and computer details.</li>
            <li>Activation: your school name and the time you agreed.</li>
            <li>Demo batches: scan counts and a confirmation code.</li>
            <li>Daily statistics: counts and computer details; no student data, file paths or template names.</li>
            <li>Update checks: a request to the download service.</li>
            <li>AI reading: only the handwriting boxes you choose, sent to Google with your own key.</li>
          </ul>
        </div>
        {setting?.required ? <p>
          Usage statistics: <strong>Required during the demo</strong>.{" "}
          <button className="btn ghost sm" onClick={() => openLegal("privacy")}>Why?</button>
        </p> : licence.type === "paid" ? <label className="row gap-3">
          <input
            type="checkbox" role="switch" aria-label="Usage statistics"
            checked={setting?.enabled ?? false} disabled={busy || !setting || licence.type !== "paid"}
            onChange={(event) => void change(event.target.checked)}
          />
          Usage statistics
        </label> : null}
        <p className="small muted">
          Completed days are sent once a day when online. Today is saved for tomorrow.
          Turning statistics off deletes pending statistics; licence checks continue.
        </p>
        <div className="row wrap gap-3">
          <Button onClick={() => void usagePreview().then(setJson).catch(() =>
            toast("error", "The pending statistics could not be opened. Try again."))}>
            See exactly what CRATOR sends
          </Button>
          <Button variant="ghost" onClick={() => openLegal("privacy")}>Privacy policy</Button>
          <Button variant="ghost" onClick={() => openLegal("terms")}>Terms of use</Button>
          <Button variant="ghost" onClick={() => openLegal("refund")}>Refund policy</Button>
          <Button variant="ghost" onClick={() => openLegal("open-source")}>Open-source licences</Button>
        </div>
      </div>
    </Panel>
    <Dialog open={json !== null} onClose={() => setJson(null)} title="Exactly what CRATOR sends" size="wide">
      <p className="small muted">
        These are the exact bytes of the next statistics request. An empty list means no completed days are waiting.
      </p>
      <pre className="usage-json" tabIndex={0}>{json}</pre>
    </Dialog>
  </div>;
}
