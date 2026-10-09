import { ChapterBody, type RenderContext } from "../guide/markdown";
import { legalChapter, legalMetadata } from "../legal/content";
import { Dialog } from "../ui";
import type { LegalName } from "./Privacy";
import "../styles/guide.css";

export function LegalPage({ name, close }: { name: LegalName | null; close: () => void }) {
  const context: RenderContext = {
    hl: /(\{\{[A-Z_]+\}\})/g, go: () => void 0, shotUrl: () => undefined, openShot: () => void 0, eager: true,
  };
  return <Dialog open={name !== null} onClose={close} title={name ? legalMetadata(name).title : ""} size="wide">
    {name && <article className="gd-body legal-body">
      <p className="small muted">Version {legalMetadata(name).version} · Effective {legalMetadata(name).effective}</p>
      <ChapterBody chapter={legalChapter(name)} base={context} hl={null} hlTopic={null}
        flash={null} withIds={false} onCopy={() => void 0} />
    </article>}
  </Dialog>;
}
