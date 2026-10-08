import { signPayload, type SignedEnvelope } from "./crypto";
import { blockedVersions } from "./db";
import type { Env, KeyRow, PcRow } from "./types";

export async function issueLease(env: Env, key: KeyRow, pc: PcRow, install: string, now: number, offline: boolean): Promise<SignedEnvelope> {
  let expires = now + Number(offline ? env.OFFLINE_DAYS : env.LEASE_DAYS) * 86400;
  if (key.valid_until !== null) expires = Math.min(expires, key.valid_until);
  let demo: Record<string, unknown> | null = null;
  if (key.type === "demo") {
    const startedAt = key.demo_started_at ?? now;
    const endsAt = startedAt + (key.demo_days ?? Number(env.DEMO_DAYS)) * 86400;
    expires = Math.min(expires, endsAt);
    demo = {
      startedAt,
      endsAt,
      scansTotal: key.demo_scans_total ?? 0,
      scansLeft: Math.max(0, (key.demo_scans_total ?? 0) - key.demo_scans_used),
      vm: pc.is_vm === 1
    };
  }
  const paid = key.type === "paid";
  const payload: Record<string, unknown> = {
    aud: "crator",
    blockedVersions: await blockedVersions(env),
    demo,
    expires,
    features: {
      ai: true,
      evaluateAny: paid,
      exportTemplates: paid,
      watermark: !paid
    },
    fp: { uuid: pc.fp_uuid, disk: pc.fp_disk, guid: pc.fp_guid, board: pc.fp_board },
    install,
    issued: now,
    keyId: key.id,
    kid: env.ACTIVE_KID,
    licensee: (key.customer_school || key.customer_name).slice(0, 80),
    offline,
    pcId: pc.id,
    seats: key.seats,
    serverTime: now,
    status: key.status,
    t: "lease",
    templateKey: pc.template_key,
    type: key.type,
    updatesUntil: key.type === "demo" ? null : key.updates_until,
    v: 1,
    validUntil: key.valid_until
  };
  return signPayload(payload, env);
}
