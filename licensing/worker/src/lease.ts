import { signPayload, type SignedEnvelope } from "./crypto";
import { ApiError } from "./http";
import type { Env, KeyRow, PcRow } from "./types";

export async function issueLease(env: Env, key: KeyRow, pc: PcRow, install: string, now: number, offline: boolean): Promise<SignedEnvelope> {
  // Rights and their displayed counters come from one database snapshot.
  const current = await env.DB.prepare(`SELECT k.*,
    (SELECT COUNT(*) FROM seats WHERE key_id=k.id AND active=1) AS seats_used,
    CASE WHEN k.type='paid' THEN MAX(0,k.moves_per_year-
      (SELECT COUNT(*) FROM seat_events WHERE key_id=k.id
        AND event IN ('move','deactivation') AND at>?2)) ELSE NULL END AS moves_left,
    (SELECT json_group_array(version) FROM
      (SELECT version FROM releases_policy WHERE state='blocked' ORDER BY version)) AS blocked_versions
    FROM keys k WHERE k.id=?1`).bind(key.id, now - 365 * 86400)
    .first<KeyRow & { seats_used: number; moves_left: number | null; blocked_versions: string }>();
  if (!current) throw new ApiError("server_error", 500);
  key = current;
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
    blockedVersions: JSON.parse(current.blocked_versions),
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
    seatsUsed: current.seats_used,
    movesLeft: current.moves_left,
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
