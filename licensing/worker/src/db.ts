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
  const clauses = present.map((field, index) => `(fp_${field} <> '' AND fp_${field} = ?${index + 1})`).join(" OR ");
  if (!clauses) return null;
  const equal = present.map((field, index) => `(fp_${field}<>'' AND fp_${field}=?${index + 1})`).join("+");
  const stored = fields.map(field => `(fp_${field}<>'')`).join("+");
  // Preserve the partial-index OR lookup and rank matching PCs entirely in D1.
  return env.DB.prepare(`SELECT * FROM pcs WHERE (${clauses})
    AND ((${equal})>=2 OR ((${stored})=1 AND (${equal})=1))
    ORDER BY (${equal}) DESC,last_seen DESC LIMIT 1`)
    .bind(...present.map(field => fp[field])).first<PcRow>();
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
    SELECT ?1, ?2, ?3, ?4, ?5, ?6, ?7, ?8, ?9, ?9, ?10, ?11, ?12, ?13
    WHERE NOT EXISTS (SELECT 1 FROM pcs WHERE
      ${pcMatchesSql(["?2", "?3", "?4", "?5"])})`)
    .bind(pc.id, pc.fp_uuid, pc.fp_disk, pc.fp_guid, pc.fp_board, pc.template_key, pc.is_vm, pc.vm_vendor,
      now, pc.last_app_version, pc.last_os_name, pc.last_os_version, pc.last_os_build).run();
  const stored = await findPc(env, fp);
  if (!stored) throw new ApiError("server_error", 500);
  return stored;
}

function pcMatchesSql(parameters: string[]): string {
  const fields = ["uuid", "disk", "guid", "board"];
  const equal = fields.map((field, index) => `(fp_${field}<>'' AND fp_${field}=${parameters[index]})`).join("+");
  const present = fields.map(field => `(fp_${field}<>'')`).join("+");
  const candidates = fields.map((field, index) => `(fp_${field}<>'' AND fp_${field}=${parameters[index]})`).join(" OR ");
  return `(${candidates}) AND ((${equal})>=2 OR ((${present})=1 AND (${equal})=1))`;
}

export async function findOrCreatePc(env: Env, fp: Fingerprint, vm: VmInfo, now: number, app?: AppInfo, os?: OsInfo): Promise<PcRow> {
  return (await findPc(env, fp)) ?? createPc(env, fp, vm, now, app, os);
}

export async function updatePc(env: Env, pc: PcRow, fp: Fingerprint, now: number, vm?: VmInfo, app?: AppInfo, os?: OsInfo): Promise<PcRow> {
  const updated = await env.DB.prepare(`UPDATE pcs SET
    fp_uuid=COALESCE(NULLIF(?2,''),fp_uuid),fp_disk=COALESCE(NULLIF(?3,''),fp_disk),
    fp_guid=COALESCE(NULLIF(?4,''),fp_guid),fp_board=COALESCE(NULLIF(?5,''),fp_board),
    is_vm=COALESCE(?6,is_vm),vm_vendor=COALESCE(?7,vm_vendor),last_seen=MAX(last_seen,?8),
    last_app_version=COALESCE(?9,last_app_version),last_os_name=COALESCE(?10,last_os_name),
    last_os_version=COALESCE(?11,last_os_version),last_os_build=COALESCE(?12,last_os_build)
    WHERE id=?1 RETURNING *`)
    .bind(pc.id, fp.uuid, fp.disk, fp.guid, fp.board, vm ? (vm.is ? 1 : 0) : null, vm?.vendor ?? null,
      now, app?.version ?? null, os?.name ?? null, os?.version ?? null, os?.build ?? null).first<PcRow>();
  if (!updated) throw new ApiError("server_error", 500);
  return updated;
}

export async function activeSeat(env: Env, keyId: string, pcId: string): Promise<SeatRow | null> {
  return env.DB.prepare("SELECT * FROM seats WHERE key_id=?1 AND pc_id=?2 AND active=1").bind(keyId, pcId).first<SeatRow>();
}

export async function movesUsed(env: Env, keyId: string, now: number): Promise<number> {
  const row = await env.DB.prepare(`SELECT COUNT(*) AS count FROM seat_events
    WHERE key_id=?1 AND event IN ('deactivation','move')
    AND at>MAX(?2,COALESCE((SELECT moves_reset_at FROM keys WHERE id=?1),?2))`)
    .bind(keyId, now - 365 * 86400).first<{ count: number }>();
  return row?.count ?? 0;
}

export async function movesLeft(env: Env, key: KeyRow, now: number): Promise<number> {
  return Math.max(0, key.moves_per_year - await movesUsed(env, key.id, now));
}

function seatSql(env: Env, key: Pick<KeyRow, "id">, pc: PcRow, install: string, now: number) {
  const eligible = `FROM keys k JOIN pcs p ON p.id=?2 WHERE k.id=?1
    AND k.status='active' AND (k.valid_until IS NULL OR k.valid_until>?4)
    AND (k.type='paid' OR (
      (k.demo_started_at IS NULL OR (?4<k.demo_started_at+k.demo_days*86400 AND k.demo_scans_used<k.demo_scans_total))
      AND (p.demo_used=0 OR k.allow_repeat_demo=1 OR p.allow_demo_again=1
        OR EXISTS(SELECT 1 FROM seats WHERE key_id=k.id AND pc_id=p.id))))`;
  const available = `(EXISTS(SELECT 1 FROM seats WHERE key_id=?1 AND pc_id=?2 AND active=1)
    OR (SELECT COUNT(*) FROM seats WHERE key_id=?1 AND active=1)<k.seats)`;
  const upsert = `ON CONFLICT(key_id,pc_id) DO UPDATE SET install=excluded.install,active=1,
    activated_at=CASE WHEN seats.active=1 THEN seats.activated_at ELSE excluded.activated_at END,
    deactivated_at=NULL,last_seen=excluded.last_seen RETURNING id`;
  const bind = (sql: string): D1PreparedStatement => env.DB.prepare(sql).bind(key.id, pc.id, install, now);
  return { eligible, available, upsert, bind };
}

export function seatStatements(env: Env, key: Pick<KeyRow, "id">, pc: PcRow, install: string, now: number,
  demoIsVm = pc.is_vm === 1): D1PreparedStatement[] {
  // All eligibility reads are repeated inside the serialized D1 batch. In-memory
  // locks would not protect requests handled by other Worker isolates.
  const { eligible, available, upsert, bind } = seatSql(env, key, pc, install, now);
  return [
    // Consume a one-time allowance only for a new, non-repeat demo. Rearm the
    // PC inside this transaction so the following eligibility checks can take
    // the seat; the successful insert below marks demo_used again atomically.
    bind(`UPDATE pcs SET demo_used=0,allow_demo_again=0 WHERE id=?2 AND demo_used=1 AND allow_demo_again=1
      AND EXISTS(SELECT 1 ${eligible} AND ${available} AND k.type='demo' AND k.allow_repeat_demo=0
        AND NOT EXISTS(SELECT 1 FROM seats WHERE key_id=?1 AND pc_id=?2))`),
    bind(`INSERT INTO seat_events(key_id,pc_id,event,at) SELECT ?1,?2,'activation',?4 ${eligible}
      AND ${available} AND NOT EXISTS(SELECT 1 FROM seats WHERE key_id=?1 AND pc_id=?2 AND active=1)`),
    bind(`INSERT INTO seats(key_id,pc_id,install,active,activated_at,last_seen)
      SELECT ?1,?2,?3,1,?4,?4 ${eligible} AND ${available} ${upsert}`),
    env.DB.prepare(`UPDATE pcs SET demo_used=1 WHERE id=?2 AND changes()=1
      AND EXISTS(SELECT 1 FROM keys WHERE id=?1 AND type='demo')`).bind(key.id, pc.id),
    env.DB.prepare(`UPDATE keys SET demo_started_at=?4,
      demo_scans_total=COALESCE(demo_scans_total,?5),demo_days=COALESCE(demo_days,?6),updated_at=?4
      WHERE id=?1 AND type='demo' AND demo_started_at IS NULL
      AND EXISTS(SELECT 1 FROM seats WHERE key_id=?1 AND pc_id=?2 AND active=1 AND install=?3 AND last_seen=?4)`)
      .bind(key.id, pc.id, install, now, Number(demoIsVm ? env.DEMO_VM_SCANS : env.DEMO_SCANS), Number(env.DEMO_DAYS))
  ];
}

export async function takeSeat(env: Env, key: KeyRow, pc: PcRow, install: string, now: number, allowMove: boolean,
  demoIsVm = pc.is_vm === 1): Promise<void> {
  const result = await env.DB.batch(seatStatements(env, key, pc, install, now, demoIsVm));
  if (result[2]?.results.length === 1) return;

  const currentKey = (await findKeyById(env, key.id))!;
  if (currentKey.status !== "active") throw new ApiError(`key_${currentKey.status}`, 403);
  if (currentKey.valid_until !== null && currentKey.valid_until <= now) throw new ApiError("key_expired", 403);
  if (currentKey.type === "demo") {
    const currentPc = (await env.DB.prepare("SELECT * FROM pcs WHERE id=?1").bind(pc.id).first<PcRow>())!;
    const history = await env.DB.prepare("SELECT 1 FROM seats WHERE key_id=?1 AND pc_id=?2").bind(key.id, pc.id).first();
    if (currentPc.demo_used && !history && !currentKey.allow_repeat_demo
      && !currentPc.allow_demo_again) throw new ApiError("demo_used_on_pc", 403);
    if (currentKey.demo_started_at !== null
      && (now >= currentKey.demo_started_at + currentKey.demo_days! * 86400
        || currentKey.demo_scans_used >= currentKey.demo_scans_total!)) {
      throw new ApiError("demo_ended", 403);
    }
  }
  const left = await movesLeft(env, key, now);
  if (!allowMove) throw new ApiError("no_seats", 409, { seats: key.seats, movesLeft: left });
  if (left <= 0) throw new ApiError("no_moves_left", 409);
  const { eligible, upsert, bind } = seatSql(env, key, pc, install, now);
  const moved = await env.DB.batch([
    bind(`INSERT INTO seat_events(key_id,pc_id,event,at)
      SELECT ?1,(SELECT pc_id FROM seats WHERE key_id=?1 AND active=1 ORDER BY last_seen,id LIMIT 1),'move',?4
      ${eligible} AND k.type='paid'
      AND NOT EXISTS(SELECT 1 FROM seats WHERE key_id=?1 AND pc_id=?2 AND active=1)
      AND (SELECT COUNT(*) FROM seats WHERE key_id=?1 AND active=1)>=k.seats
      AND (SELECT COUNT(*) FROM seat_events WHERE key_id=?1 AND event IN ('move','deactivation')
        AND at>MAX(?4-31536000,COALESCE(k.moves_reset_at,?4-31536000)))<k.moves_per_year`),
    bind(`UPDATE seats SET active=0,deactivated_at=?4,last_seen=?4 WHERE key_id=?1 AND active=1
      AND pc_id=(SELECT pc_id FROM seat_events WHERE id=last_insert_rowid()) AND changes()=1`),
    bind(`INSERT INTO seats(key_id,pc_id,install,active,activated_at,last_seen)
      SELECT ?1,?2,?3,1,?4,?4 WHERE changes()=1 ${upsert}`),
    bind("INSERT INTO seat_events(key_id,pc_id,event,at) SELECT ?1,?2,'activation',?4 WHERE changes()=1")
  ]);
  if (moved[2]?.results.length !== 1) {
    if (await movesLeft(env, currentKey, now) <= 0) throw new ApiError("no_moves_left", 409);
    throw new ApiError("no_seats", 409, { seats: currentKey.seats, movesLeft: await movesLeft(env, currentKey, now) });
  }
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
  const result = await env.DB.batch([
    env.DB.prepare(`UPDATE seats SET active=0,deactivated_at=?2,last_seen=?2 WHERE id=?1 AND active=1
      AND (?3=0 OR (SELECT moves_per_year FROM keys WHERE id=?4)>
        (SELECT COUNT(*) FROM seat_events WHERE key_id=?4 AND event IN ('move','deactivation')
          AND at>MAX(?2-31536000,COALESCE((SELECT moves_reset_at FROM keys WHERE id=?4),?2-31536000)))) RETURNING id`)
      .bind(seat.id, now, countsAsMove ? 1 : 0, key.id),
    env.DB.prepare("INSERT INTO seat_events(key_id,pc_id,event,at) SELECT ?1,?2,?3,?4 WHERE changes()=1")
      .bind(key.id, pcId, countsAsMove ? "deactivation" : "admin_deactivation", now),
    ...extraStatements
  ]);
  if (result[0]?.results.length !== 1) {
    if (countsAsMove && await activeSeat(env, key.id, pcId)) throw new ApiError("no_moves_left", 409);
    throw new ApiError("not_activated", 409);
  }
  return movesLeft(env, key, now);
}

export async function blockedVersions(env: Env): Promise<string[]> {
  const rows = await env.DB.prepare("SELECT version FROM releases_policy WHERE state='blocked' ORDER BY version LIMIT 101")
    .all<{ version: string }>();
  if (rows.results.length > 100) throw new ApiError("count_too_large", 409);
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
    env.DB.prepare("DELETE FROM rate_limits WHERE expires_at <= ?1").bind(now),
    env.DB.prepare("DELETE FROM tickets WHERE sealed=0 AND created_at < ?1").bind(now - 37 * 86400),
    env.DB.prepare("DELETE FROM telemetry_daily WHERE day < ?1").bind(telemetryDay)
  ]);
}
