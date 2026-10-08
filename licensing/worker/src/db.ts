import { hmacHex, randomId, randomTemplateKey } from "./crypto";
import { ApiError } from "./http";
import type { AppInfo, Env, Fingerprint, KeyRow, OsInfo, PcRow, SeatRow, VmInfo } from "./types";

export async function findKey(env: Env, normalized: string): Promise<KeyRow | null> {
  const keyHash = await hmacHex(env.KEY_PEPPER, normalized);
  return env.DB.prepare("SELECT * FROM keys WHERE key_hash = ?1").bind(keyHash).first<KeyRow>();
}

export async function findKeyById(env: Env, id: string): Promise<KeyRow | null> {
  return env.DB.prepare("SELECT * FROM keys WHERE id = ?1").bind(id).first<KeyRow>();
}

export async function findPc(env: Env, fp: Fingerprint): Promise<PcRow | null> {
  const fields = ["uuid", "disk", "guid", "board"] as const;
  const present = fields.filter((field) => fp[field] !== "");
  const clauses = present.map((field) => `fp_${field} = ?`).join(" OR ");
  if (!clauses) return null;
  const candidates = await env.DB.prepare(`SELECT * FROM pcs WHERE ${clauses}`).bind(...present.map((field) => fp[field])).all<PcRow>();
  let best: { pc: PcRow; equal: number } | null = null;
  for (const pc of candidates.results) {
    let equal = 0;
    let stored = 0;
    for (const field of fields) {
      const value = pc[`fp_${field}`];
      if (value !== "") {
        stored += 1;
        if (fp[field] !== "" && value === fp[field]) equal += 1;
      }
    }
    const matches = stored < 2 ? stored > 0 && equal === stored : equal >= 2;
    if (matches && (!best || equal > best.equal || (equal === best.equal && pc.last_seen > best.pc.last_seen))) best = { pc, equal };
  }
  return best?.pc ?? null;
}

export async function createPc(env: Env, fp: Fingerprint, vm: VmInfo, now: number, app?: AppInfo, os?: OsInfo): Promise<PcRow> {
  const pc: PcRow = {
    id: randomId("p_"), fp_uuid: fp.uuid, fp_disk: fp.disk, fp_guid: fp.guid, fp_board: fp.board,
    template_key: randomTemplateKey(), is_vm: vm.is ? 1 : 0, vm_vendor: vm.vendor,
    demo_used: 0, allow_demo_again: 0, first_seen: now, last_seen: now,
    last_app_version: app?.version ?? "", last_os_name: os?.name ?? "",
    last_os_version: os?.version ?? "", last_os_build: os?.build ?? ""
  };
  await env.DB.prepare(`INSERT INTO pcs
    (id, fp_uuid, fp_disk, fp_guid, fp_board, template_key, is_vm, vm_vendor, first_seen, last_seen,
     last_app_version, last_os_name, last_os_version, last_os_build)
    VALUES (?1, ?2, ?3, ?4, ?5, ?6, ?7, ?8, ?9, ?9, ?10, ?11, ?12, ?13)`)
    .bind(pc.id, pc.fp_uuid, pc.fp_disk, pc.fp_guid, pc.fp_board, pc.template_key, pc.is_vm, pc.vm_vendor,
      now, pc.last_app_version, pc.last_os_name, pc.last_os_version, pc.last_os_build).run();
  return pc;
}

export async function findOrCreatePc(env: Env, fp: Fingerprint, vm: VmInfo, now: number, app?: AppInfo, os?: OsInfo): Promise<PcRow> {
  return (await findPc(env, fp)) ?? createPc(env, fp, vm, now, app, os);
}

export async function updatePc(env: Env, pc: PcRow, fp: Fingerprint, now: number, vm?: VmInfo, app?: AppInfo, os?: OsInfo): Promise<PcRow> {
  const next: PcRow = {
    ...pc,
    fp_uuid: fp.uuid || pc.fp_uuid,
    fp_disk: fp.disk || pc.fp_disk,
    fp_guid: fp.guid || pc.fp_guid,
    fp_board: fp.board || pc.fp_board,
    is_vm: vm ? (vm.is ? 1 : 0) : pc.is_vm,
    vm_vendor: vm?.vendor ?? pc.vm_vendor,
    last_seen: now,
    last_app_version: app?.version ?? pc.last_app_version,
    last_os_name: os?.name ?? pc.last_os_name,
    last_os_version: os?.version ?? pc.last_os_version,
    last_os_build: os?.build ?? pc.last_os_build
  };
  await env.DB.prepare(`UPDATE pcs SET fp_uuid=?2, fp_disk=?3, fp_guid=?4, fp_board=?5,
    is_vm=?6, vm_vendor=?7, last_seen=?8, last_app_version=?9, last_os_name=?10,
    last_os_version=?11, last_os_build=?12 WHERE id=?1`)
    .bind(next.id, next.fp_uuid, next.fp_disk, next.fp_guid, next.fp_board, next.is_vm, next.vm_vendor,
      next.last_seen, next.last_app_version, next.last_os_name, next.last_os_version, next.last_os_build).run();
  return next;
}

export async function activeSeat(env: Env, keyId: string, pcId: string): Promise<SeatRow | null> {
  return env.DB.prepare("SELECT * FROM seats WHERE key_id=?1 AND pc_id=?2 AND active=1").bind(keyId, pcId).first<SeatRow>();
}

export async function movesUsed(env: Env, keyId: string, now: number): Promise<number> {
  const row = await env.DB.prepare(`SELECT COUNT(*) AS count FROM seat_events
    WHERE key_id=?1 AND event IN ('deactivation','move') AND at>?2`).bind(keyId, now - 365 * 86400).first<{ count: number }>();
  return row?.count ?? 0;
}

export async function movesLeft(env: Env, key: KeyRow, now: number): Promise<number> {
  return Math.max(0, key.moves_per_year - await movesUsed(env, key.id, now));
}

async function recordActivation(env: Env, keyId: string, pcId: string, now: number): Promise<void> {
  await env.DB.prepare("INSERT INTO seat_events(key_id,pc_id,event,at) VALUES(?1,?2,'activation',?3)").bind(keyId, pcId, now).run();
}

export async function takeSeat(env: Env, key: KeyRow, pc: PcRow, install: string, now: number, allowMove: boolean): Promise<void> {
  const current = await activeSeat(env, key.id, pc.id);
  if (current) {
    await env.DB.prepare("UPDATE seats SET install=?2,last_seen=?3 WHERE id=?1").bind(current.id, install, now).run();
    return;
  }

  const existing = await env.DB.prepare("SELECT * FROM seats WHERE key_id=?1 AND pc_id=?2").bind(key.id, pc.id).first<SeatRow>();
  let result: D1Result;
  if (existing) {
    result = await env.DB.prepare(`UPDATE seats SET install=?2,active=1,activated_at=?3,deactivated_at=NULL,last_seen=?3
      WHERE id=?1 AND active=0 AND (SELECT COUNT(*) FROM seats WHERE key_id=?4 AND active=1) < ?5`)
      .bind(existing.id, install, now, key.id, key.seats).run();
  } else {
    result = await env.DB.prepare(`INSERT INTO seats(key_id,pc_id,install,active,activated_at,last_seen)
      SELECT ?1,?2,?3,1,?4,?4 WHERE (SELECT COUNT(*) FROM seats WHERE key_id=?1 AND active=1) < ?5`)
      .bind(key.id, pc.id, install, now, key.seats).run();
  }
  if ((result.meta.changes ?? 0) === 1) {
    await recordActivation(env, key.id, pc.id, now);
    return;
  }

  const left = await movesLeft(env, key, now);
  if (!allowMove) throw new ApiError("no_seats", 409, { seats: key.seats, movesLeft: left });
  if (left <= 0) throw new ApiError("no_moves_left", 409);
  const victim = await env.DB.prepare("SELECT * FROM seats WHERE key_id=?1 AND active=1 ORDER BY last_seen ASC,id ASC LIMIT 1").bind(key.id).first<SeatRow>();
  if (!victim) throw new ApiError("server_error", 500);
  const activate = existing
    ? env.DB.prepare("UPDATE seats SET install=?2,active=1,activated_at=?3,deactivated_at=NULL,last_seen=?3 WHERE id=?1").bind(existing.id, install, now)
    : env.DB.prepare("INSERT INTO seats(key_id,pc_id,install,active,activated_at,last_seen) VALUES(?1,?2,?3,1,?4,?4)").bind(key.id, pc.id, install, now);
  await env.DB.batch([
    env.DB.prepare("UPDATE seats SET active=0,deactivated_at=?2,last_seen=?2 WHERE id=?1").bind(victim.id, now),
    env.DB.prepare("INSERT INTO seat_events(key_id,pc_id,event,at) VALUES(?1,?2,'move',?3)").bind(key.id, victim.pc_id, now),
    activate,
    env.DB.prepare("INSERT INTO seat_events(key_id,pc_id,event,at) VALUES(?1,?2,'activation',?3)").bind(key.id, pc.id, now)
  ]);
}

export async function deactivateSeat(
  env: Env, key: KeyRow, pcId: string, now: number, countsAsMove: boolean, extraStatements: D1PreparedStatement[] = []
): Promise<number> {
  const seat = await activeSeat(env, key.id, pcId);
  if (!seat) throw new ApiError("not_activated", 409);
  if (countsAsMove) {
    const left = await movesLeft(env, key, now);
    if (left <= 0) throw new ApiError("no_moves_left", 409);
  }
  await env.DB.batch([
    env.DB.prepare("UPDATE seats SET active=0,deactivated_at=?2,last_seen=?2 WHERE id=?1").bind(seat.id, now),
    env.DB.prepare("INSERT INTO seat_events(key_id,pc_id,event,at) VALUES(?1,?2,?3,?4)")
      .bind(key.id, pcId, countsAsMove ? "deactivation" : "admin_deactivation", now),
    ...extraStatements
  ]);
  return movesLeft(env, key, now);
}

export async function blockedVersions(env: Env): Promise<string[]> {
  const rows = await env.DB.prepare("SELECT version FROM releases_policy WHERE state='blocked' ORDER BY version").all<{ version: string }>();
  return rows.results.map((row) => row.version);
}

export async function checkRateLimit(
  env: Env, route: string, subject: string, limit: number, windowSeconds: number, now: number
): Promise<void> {
  const subjectHash = await hmacHex(env.KEY_PEPPER, subject);
  const windowStart = Math.floor(now / windowSeconds) * windowSeconds;
  const expiresAt = now + 2 * 86400;
  const row = await env.DB.prepare(`INSERT INTO rate_limits(route,subject_hash,window_start,count,expires_at)
    VALUES(?1,?2,?3,1,?4)
    ON CONFLICT(route,subject_hash,window_start) DO UPDATE SET count=count+1,expires_at=excluded.expires_at
    RETURNING count`).bind(route, subjectHash, windowStart, expiresAt).first<{ count: number }>();
  if ((row?.count ?? 1) > limit) {
    throw new ApiError("rate_limited", 429, { retryAfter: Math.max(1, windowStart + windowSeconds - now) });
  }
}

export function clientIp(request: Request): string {
  return request.headers.get("CF-Connecting-IP") || "unknown";
}

export async function cleanup(env: Env, now: number): Promise<void> {
  const telemetryDay = new Date((now - 400 * 86400) * 1000).toISOString().slice(0, 10);
  await env.DB.batch([
    env.DB.prepare("DELETE FROM rate_limits WHERE expires_at < ?1").bind(now),
    env.DB.prepare("DELETE FROM tickets WHERE sealed=0 AND created_at < ?1").bind(now - 37 * 86400),
    env.DB.prepare("DELETE FROM telemetry_daily WHERE day < ?1").bind(telemetryDay)
  ]);
}
