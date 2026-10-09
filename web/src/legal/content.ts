import { parseChapter } from "../guide/parse";
import type { LegalName } from "../components/Privacy";

const files = import.meta.glob("./*.md", { query: "?raw", import: "default", eager: true }) as Record<string, string>;
export function legalMetadata(name: Exclude<LegalName, "open-source">) {
  const front = files[`./${name}.md`].split("---", 3)[1];
  return Object.fromEntries(front.trim().split("\n").filter((line) => line.includes(": "))
    .map((line) => [line.slice(0, line.indexOf(": ")), line.slice(line.indexOf(": ") + 2).trim()]));
}
export function termsAcceptance(institution: string) {
  return {
    version: legalMetadata("terms").version,
    privacyVersion: legalMetadata("privacy").version,
    acceptedAt: Math.floor(Date.now() / 1000),
    institution: institution.trim(),
  };
}
export function legalChapter(name: Exclude<LegalName, "open-source">) {
  const raw = files[`./${name}.md`];
  const title = legalMetadata(name).title;
  const body = raw.slice(raw.indexOf("---", 3) + 3);
  return parseChapter(`---\nid: legal-${name}\ntitle: ${title}\norder: 0\nicon: BookOpen\n---\n${body}`, `${name}.md`);
}
