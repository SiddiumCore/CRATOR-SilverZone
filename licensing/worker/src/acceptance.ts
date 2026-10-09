import { bad, integer, object, string } from "./validation";
import type { Env } from "./types";

export interface TermsAcceptance {
  version: string;
  privacyVersion: string;
  acceptedAt: number;
  institution: string;
}

export function parseTerms(value: unknown): TermsAcceptance | null {
  if (value === undefined) return null;
  const source = object(value, "terms");
  const fields = ["version", "privacyVersion", "acceptedAt", "institution"];
  if (Object.keys(source).some((field) => !fields.includes(field))) bad("terms.additionalProperties");
  const version = /^[0-9]{4}-(?:0[1-9]|1[0-2])-[1-9][0-9]{0,2}$/;
  const institution = string(source, "institution", 120, { min: 1 });
  if (institution !== institution.trim() || /[\u0000-\u001f\u007f-\u009f\ud800-\udfff]/u.test(institution)) {
    bad("terms.institution");
  }
  for (const name of ["version", "privacyVersion"]) {
    if (typeof source[name] !== "string" || source[name] !== source[name].trim()) bad(`terms.${name}`);
  }
  return {
    version: string(source, "version", 11, { min: 9, pattern: version }),
    privacyVersion: string(source, "privacyVersion", 11, { min: 9, pattern: version }),
    acceptedAt: integer(source, "acceptedAt", 1, 253402300799)!,
    institution
  };
}

export async function recordTerms(
  env: Env, keyId: string, pcId: string, install: string, terms: TermsAcceptance | null, now: number,
  suppressDuplicate = false
): Promise<void> {
  if (!terms) return;
  // A renewal retry carries the same agreement after a lost response. The
  // indexed, atomic INSERT keeps that event once without hiding activations.
  const condition = suppressDuplicate ? `WHERE NOT EXISTS (
    SELECT 1 FROM acceptances WHERE key_id=?1 AND pc_id=?2 AND install=?3
      AND terms_version=?4 AND privacy_version=?5 AND accepted_at=?6 AND institution=?8
  )` : "";
  await env.DB.prepare(`INSERT INTO acceptances
    (key_id,pc_id,install,terms_version,privacy_version,accepted_at,received_at,institution)
    SELECT ?1,?2,?3,?4,?5,?6,?7,?8 ${condition}`)
    .bind(keyId, pcId, install, terms.version, terms.privacyVersion, terms.acceptedAt, now, terms.institution).run();
}
