import { decryptKey, encryptKey, generateLicenceKey, hmacHex, randomId } from "./crypto";
import { deactivateSeat, findKeyById, movesLeft, revokeKeyStatement } from "./db";
import { scanTotals, usageJson } from "./aggregates";
import { ApiError, json, jsonText, readJson } from "./http";
import type { AdminPrincipal, Env, KeyRow } from "./types";
import { GSTIN } from "./contact";
import { bad, boolean, integer, object, string } from "./validation";

interface NewKeyOptions {
  type: "demo" | "paid";
  customer: {
    name: string;
    school: string;
    email: string;
    phone: string;
    gstin: string;
    billingName: string;
    billingAddress: string;
  };
  seats: number;
  movesPerYear: number;
  updatesUntil: number | null;
  validUntil: number | null;
  demoScans: number | null;
  demoDays: number;
  allowOffline: boolean;
  notes: string;
}

interface NewKeyResult {
  id: string;
  key: string;
  type: "demo" | "paid";
}
interface NewKeyRecord {
  id: string;
  hash: string;
  encrypted: string;
  type: "demo" | "paid";
  seats: number;
  movesPerYear: number;
  updatesUntil: number | null;
  validUntil: number | null;
  allowOffline: number;
  customerName: string;
  customerSchool: string;
  customerEmail: string;
  customerPhone: string;
  customerGstin: string;
  customerBillingName: string;
  customerBillingAddress: string;
  notes: string;
  demoScans: number | null;
  demoDays: number;
  now: number;
}

function csv(rows: Record<string, unknown>[]): Response {
  const columns = rows.length ? Object.keys(rows[0]!) : [];
  const escape = (value: unknown): string => {
    let text = value === null || value === undefined ? "" : typeof value === "object" ? JSON.stringify(value) : String(value);
    if (typeof value === "string" && /^[\s\u0000-\u001f]*[=+@-]/u.test(text)) text = `'${text}`;
    return /[",\r\n]/.test(text) ? `"${text.replace(/"/g, '""')}"` : text;
  };
  const body = [columns.map(escape).join(","),
    ...rows.map((row) => columns.map((column) => escape(row[column])).join(","))].join("\r\n") + "\r\n";
  return new Response(body, { headers: { "Content-Type": "text/csv; charset=utf-8", "Cache-Control": "no-store" } });
}

function publicKey(row: KeyRow): Record<string, unknown> {
  const { key_hash: _hash, key_enc: _enc, ...safe } = row;
  return safe;
}

async function audit(env: Env, principal: AdminPrincipal, action: string, target: string, changes: unknown, now: number): Promise<void> {
  await auditStatement(env, principal, action, target, changes, now).run();
}

function auditStatement(env: Env, principal: AdminPrincipal, action: string, target: string, changes: unknown,
  now: number, conditional = false): D1PreparedStatement {
  return env.DB.prepare(`
    INSERT INTO audit(actor,action,target_id,at,changes_json)
    SELECT ?1,?2,?3,?4,?5${conditional ? " WHERE changes()=1" : ""}
  `)
    .bind(principal.actor, action, target, now, JSON.stringify(changes));
}

function nullableTime(source: Record<string, unknown>, field: string, fallback: number | null): number | null {
  if (!(field in source)) return fallback;
  if (source[field] === null) return null;
  return integer(source, field, 0, 9_999_999_999)!;
}

function queryInteger(url: URL, field: string, fallback: number, min: number, max: number): number {
  const raw = url.searchParams.get(field);
  if (raw === null) return fallback;
  if (!/^[0-9]{1,10}$/.test(raw)) bad(field);
  const value = Number(raw);
  if (!Number.isSafeInteger(value) || value < min || value > max) bad(field);
  return value;
}

function customerFrom(value: unknown): NewKeyOptions["customer"] {
  const source = value === undefined ? {} : object(value, "customer");
  const gstin = string(source, "gstin", 15, { optional: true });
  if (gstin && !GSTIN.test(gstin)) bad("customer.gstin");
  return {
    name: string(source, "name", 80, { optional: true }),
    school: string(source, "school", 80, { optional: true }),
    email: string(source, "email", 254, { optional: true }),
    phone: string(source, "phone", 40, { optional: true }),
    gstin,
    billingName: string(source, "billing_name", 80, { optional: true }),
    billingAddress: string(source, "billing_address", 300, { optional: true })
  };
}

function parseNewKey(source: Record<string, unknown>, env: Env, now: number): { options: NewKeyOptions; count: number } {
  const type = string(source, "type", 4);
  if (type !== "demo" && type !== "paid") bad("type");
  const count = source.count === undefined ? 1 : integer(source, "count", 1, 100)!;
  const paid = type === "paid";
  // Validate supplied options even when demo invariants override their values.
  if (source.seats !== undefined) integer(source, "seats", 1, 100_000);
  if (source.movesPerYear !== undefined) integer(source, "movesPerYear", 0, 100_000);
  if (source.allowOffline !== undefined) boolean(source, "allowOffline");
  const seats = paid ? (source.seats === undefined ? 1 : integer(source, "seats", 1, 100_000)!) : 1;
  const movesPerYear = paid
    ? (source.movesPerYear === undefined ? Number(env.DEFAULT_MOVES) : integer(source, "movesPerYear", 0, 100_000)!) : 0;
  const updatesUntil = paid ? nullableTime(source, "updatesUntil", now + 365 * 86400) : null;
  const validUntil = nullableTime(source, "validUntil", null);
  const demoScans = type === "demo" && source.demoScans !== undefined ? integer(source, "demoScans", 0, 1_000_000_000, true) : null;
  const demoDays = type === "demo"
    ? (source.demoDays === undefined ? Number(env.DEMO_DAYS) : integer(source, "demoDays", 1, 3650)!) : Number(env.DEMO_DAYS);
  const allowOffline = paid && (source.allowOffline === undefined ? true : boolean(source, "allowOffline"));
  return {
    count,
    options: {
      type, customer: customerFrom(source.customer), seats, movesPerYear, updatesUntil, validUntil,
      demoScans, demoDays, allowOffline, notes: string(source, "notes", 2000, { optional: true })
    }
  };
}

export function insertKeyStatement(env: Env, record: NewKeyRecord, start?: { pcId: string; cap: number },
  orderId?: string): D1PreparedStatement {
  return env.DB.prepare(`INSERT INTO keys
    (id,key_hash,key_enc,type,status,seats,moves_per_year,updates_until,valid_until,allow_offline,
     customer_name,customer_school,customer_email,customer_phone,notes,demo_scans_total,demo_scans_used,demo_days,created_at,updated_at,origin,
     customer_gstin,customer_billing_name,customer_billing_address)
    SELECT ?1,?2,?3,?4,'active',?5,?6,?7,?8,?9,?10,?11,?12,?13,?14,?15,0,?16,?17,?17,?18,?19,?20,?21
    ${start ? `WHERE EXISTS(SELECT 1 FROM pcs WHERE id=?22 AND (demo_used=0 OR allow_demo_again=1))
      AND NOT EXISTS(SELECT 1 FROM seats s JOIN keys k ON k.id=s.key_id WHERE s.pc_id=?22 AND s.active=1
        AND k.type='demo' AND k.status='active' AND (k.valid_until IS NULL OR k.valid_until>?17)
        AND ?17<k.demo_started_at+k.demo_days*86400 AND k.demo_scans_used<k.demo_scans_total)
      AND (SELECT COUNT(*) FROM keys WHERE origin='app' AND created_at>?17-86400)<?23`
      : orderId ? "WHERE EXISTS(SELECT 1 FROM orders WHERE id=?22 AND key_id IS NULL AND status<>'refunded')" : ""}`)
    .bind(record.id, record.hash, record.encrypted, record.type, record.seats, record.movesPerYear,
      record.updatesUntil, record.validUntil, record.allowOffline, record.customerName, record.customerSchool,
      record.customerEmail, record.customerPhone, record.notes, record.demoScans, record.demoDays, record.now, start ? "app" : "admin",
      record.customerGstin, record.customerBillingName, record.customerBillingAddress,
      ...(start ? [start.pcId, start.cap] : orderId ? [orderId] : []));
}

function insertKeyRecordsStatement(env: Env, records: NewKeyRecord[]): D1PreparedStatement {
  const statement = env.DB.prepare(`INSERT INTO keys
    (id,key_hash,key_enc,type,status,seats,moves_per_year,updates_until,valid_until,allow_offline,
     customer_name,customer_school,customer_email,customer_phone,notes,demo_scans_total,demo_scans_used,demo_days,created_at,updated_at,
     customer_gstin,customer_billing_name,customer_billing_address)
    SELECT
      json_extract(value,'$.id'),json_extract(value,'$.hash'),json_extract(value,'$.encrypted'),json_extract(value,'$.type'),'active',
      json_extract(value,'$.seats'),json_extract(value,'$.movesPerYear'),json_extract(value,'$.updatesUntil'),
        json_extract(value,'$.validUntil'),
      json_extract(value,'$.allowOffline'),json_extract(value,'$.customerName'),json_extract(value,'$.customerSchool'),
      json_extract(value,'$.customerEmail'),json_extract(value,'$.customerPhone'),json_extract(value,'$.notes'),
      json_extract(value,'$.demoScans'),0,json_extract(value,'$.demoDays'),json_extract(value,'$.now'),json_extract(value,'$.now'),
      json_extract(value,'$.customerGstin'),json_extract(value,'$.customerBillingName'),
      json_extract(value,'$.customerBillingAddress')
    FROM json_each(?1)`);
  return statement.bind(JSON.stringify(records));
}

export async function makeKey(env: Env, options: NewKeyOptions,
  now: number): Promise<{ result: NewKeyResult; record: NewKeyRecord }> {
  const generated = await generateLicenceKey();
  const id = randomId("k_");
  const hash = await hmacHex(env.KEY_PEPPER, generated.normalized);
  const encrypted = await encryptKey(generated.normalized, env);
  const record: NewKeyRecord = {
    id, hash, encrypted, type: options.type, seats: options.seats, movesPerYear: options.movesPerYear,
    updatesUntil: options.updatesUntil, validUntil: options.validUntil, allowOffline: options.allowOffline ? 1 : 0,
    customerName: options.customer.name, customerSchool: options.customer.school,
    customerEmail: options.customer.email, customerPhone: options.customer.phone, customerGstin: options.customer.gstin,
    customerBillingName: options.customer.billingName, customerBillingAddress: options.customer.billingAddress, notes: options.notes,
    demoScans: options.demoScans, demoDays: options.demoDays, now
  };
  return { result: { id, key: generated.display, type: options.type }, record };
}

export async function createKeys(
  env: Env, options: NewKeyOptions, count: number, now: number,
  extras?: (keys: NewKeyResult[]) => D1PreparedStatement[]
): Promise<NewKeyResult[]> {
  if (!Number.isInteger(count) || count < 1 || count > 100) bad("count");
  // Warm the cached HMAC/AES imports once before starting concurrent crypto work.
  const first = await makeKey(env, options, now);
  const rest = await Promise.all(Array.from({ length: count - 1 }, () => makeKey(env, options, now)));
  const allMade = [first, ...rest];
  const statements = [insertKeyRecordsStatement(env, allMade.map(item => item.record))];
  const output = allMade.map((item) => item.result);
  if (extras) statements.push(...extras(output));
  await env.DB.batch(statements);
  return output;
}

async function overview(env: Env, now: number): Promise<Response> {
  const [keys, seats, demos, starts, activations, scans] = await Promise.all([
    env.DB.prepare("SELECT type,status,COUNT(*) AS count FROM keys GROUP BY type,status").all(),
    env.DB.prepare(`SELECT COUNT(*) AS count FROM seats s JOIN keys k ON k.id=s.key_id
      WHERE s.active=1 AND k.type='paid' AND k.status='active' AND (k.valid_until IS NULL OR k.valid_until>?1)`)
      .bind(now).first<{ count: number }>(),
    env.DB.prepare(`SELECT COUNT(DISTINCT k.id) AS count FROM keys k JOIN seats s ON s.key_id=k.id AND s.active=1
      WHERE k.type='demo' AND k.status='active' AND (k.valid_until IS NULL OR k.valid_until>?1)
      AND ?1<k.demo_started_at+k.demo_days*86400 AND k.demo_scans_used<k.demo_scans_total`).bind(now).first<{ count: number }>(),
    env.DB.prepare(`SELECT COUNT(CASE WHEN created_at>?1 THEN 1 END) AS day,
      COUNT(CASE WHEN created_at>?2 THEN 1 END) AS d7,COUNT(*) AS d30
      FROM keys WHERE origin='app' AND created_at>?3`)
      .bind(now - 86400, now - 7 * 86400, now - 30 * 86400).first<{ day: number; d7: number; d30: number }>(),
    env.DB.prepare(`SELECT
      SUM(CASE WHEN at>=?1 THEN 1 ELSE 0 END) AS d7,
      SUM(CASE WHEN at>=?2 THEN 1 ELSE 0 END) AS d30
      FROM seat_events WHERE event='activation'`)
    .bind(now - 7 * 86400, now - 30 * 86400)
    .first<{ d7: number | null; d30: number | null }>(),
    scanTotals(env, now)
  ]);
  const byTypeStatus: Record<string, number> = {};
  const counts = keys.results as unknown as Array<{ type: string; status: string; count: number }>;
  for (const row of counts) {
    byTypeStatus[`${row.type}.${row.status}`] = row.count;
  }
  return json({
    keys: byTypeStatus, activeSeats: seats?.count ?? 0, activePaidPcs: seats?.count ?? 0, activeDemos: demos?.count ?? 0,
    scans,
    activations: { days7: activations?.d7 ?? 0, days30: activations?.d30 ?? 0 }, demosStarted: { day: starts?.day ?? 0, days7: starts?.d7 ?? 0, days30: starts?.d30 ?? 0 },
    demoStartsPerDay: Number(env.DEMO_STARTS_PER_DAY ?? "300")
  });
}

async function listKeys(request: Request, env: Env, now: number): Promise<Response> {
  const url = new URL(request.url);
  const q = url.searchParams.get("q") ?? "";
  if (q.length > 200) bad("q");
  const type = url.searchParams.get("type");
  const status = url.searchParams.get("status");
  const origin = url.searchParams.get("origin");
  if (origin !== null && !["admin", "app"].includes(origin)) bad("origin");
  if (type !== null && type !== "demo" && type !== "paid") bad("type");
  if (status !== null && !["active", "paused", "revoked"].includes(status)) bad("status");
  const limit = queryInteger(url, "limit", 100, 1, 1000);
  const offset = queryInteger(url, "offset", 0, 0, 1_000_000_000);
  const conditions: string[] = [];
  const values: unknown[] = [];
  if (q) {
    values.push(`%${q.replace(/[\\%_]/g, "\\$&")}%`);
    conditions.push(`(id LIKE ? ESCAPE '\\' OR customer_name LIKE ? ESCAPE '\\' OR customer_school LIKE ? ESCAPE '\\'
      OR customer_email LIKE ? ESCAPE '\\' OR customer_phone LIKE ? ESCAPE '\\' OR customer_gstin LIKE ? ESCAPE '\\'
      OR customer_billing_name LIKE ? ESCAPE '\\' OR notes LIKE ? ESCAPE '\\')`);
    values.push(values[0], values[0], values[0], values[0], values[0], values[0], values[0]);
  }
  if (type === "demo" || type === "paid") {
    conditions.push("type=?");
    values.push(type);
  }
  if (status === "active" || status === "paused" || status === "revoked") {
    conditions.push("status=?");
    values.push(status);
  }
  if (origin) {
    conditions.push("origin=?");
    values.push(origin);
  }
  const where = conditions.length ? `WHERE ${conditions.join(" AND ")}` : "";
  const result = await env.DB.prepare(`SELECT *, CASE WHEN type='paid' THEN MAX(0,moves_per_year-
    (SELECT COUNT(*) FROM seat_events WHERE key_id=keys.id AND event IN ('move','deactivation')
      AND at>MAX(?,COALESCE(keys.moves_reset_at,?)))) ELSE NULL END AS moves_left
    FROM keys ${where} ORDER BY created_at DESC,id LIMIT
      ? OFFSET ?`).bind(now - 365 * 86400, now - 365 * 86400, ...values, limit, offset).all<KeyRow>();
  return json({ keys: result.results.map(publicKey), limit, offset });
}

async function keyDetail(env: Env, id: string, now: number, url?: URL): Promise<Response> {
  const key = await findKeyById(env, id);
  if (!key) throw new ApiError("not_found", 404);
  const limit = url ? queryInteger(url, "seatsLimit", 100, 1, 1000) : 100;
  const offset = url ? queryInteger(url, "seatsOffset", 0, 0, 1_000_000_000) : 0;
  const [seats, tickets, events, trail, left, acceptances] = await Promise.all([
    env.DB.prepare(`SELECT s.id,s.install,s.active,s.activated_at,s.deactivated_at,s.last_seen,
      p.id AS pc_id,p.is_vm,p.vm_vendor,p.last_app_version,p.last_os_name,p.last_os_version,p.last_os_build,
      a.terms_version,a.privacy_version,a.accepted_at,a.institution
      FROM seats s JOIN pcs p ON p.id=s.pc_id
      LEFT JOIN acceptances a ON a.id=(SELECT id FROM acceptances
        WHERE key_id=s.key_id AND pc_id=s.pc_id AND install=s.install ORDER BY id DESC LIMIT 1)
      WHERE s.key_id=?1 ORDER BY s.active DESC,s.last_seen DESC,
        s.id LIMIT ?2 OFFSET ?3`).bind(id, limit + 1, offset).all(),
    env.DB.prepare(`
      SELECT id,pc_id,run_id,granted,created_at,expires_at,sealed,used,digest,sealed_at FROM tickets
      WHERE key_id=?1 ORDER BY created_at DESC LIMIT 50
    `).bind(id).all(),
    env.DB.prepare("SELECT pc_id,event,at FROM seat_events WHERE key_id=?1 ORDER BY at DESC,id DESC LIMIT 100").bind(id).all(),
    env.DB.prepare(`SELECT * FROM audit WHERE target_id=?1 OR target_id LIKE ?2
      OR (action='key.create' AND EXISTS(SELECT 1 FROM json_each(audit.changes_json,'$.ids') WHERE value=?1))
      OR (action='key.replace' AND json_extract(changes_json,'$.replacementId')=?1)
      ORDER BY at DESC,id DESC LIMIT 100`)
      .bind(id, `${id}:%`).all(),
    key.type === "paid" ? movesLeft(env, key, now) : Promise.resolve(null),
    env.DB.prepare(`SELECT pc_id,install,terms_version,privacy_version,accepted_at,received_at,institution
      FROM acceptances WHERE key_id=?1 ORDER BY id DESC LIMIT ?2 OFFSET ?3`).bind(id, limit + 1, offset).all()
  ]);
  return json({ key: publicKey(key), movesLeft: left, seats: seats.results.slice(0, limit),
    seatsNext: seats.results.length > limit ? offset + limit : null, tickets: tickets.results,
      events: events.results, audit: trail.results, acceptances: acceptances.results.slice(0, limit),
      acceptancesNext: acceptances.results.length > limit ? offset + limit : null });
}

async function patchKey(request: Request, env: Env, principal: AdminPrincipal, id: string, now: number): Promise<Response> {
  const key = await findKeyById(env, id);
  if (!key) throw new ApiError("not_found", 404);
  const source = object(await readJson(request));
  if (source.resetMoves !== undefined) boolean(source, "resetMoves");
  if (source.seats !== undefined) integer(source, "seats", 1, 100_000);
  if (source.movesPerYear !== undefined) integer(source, "movesPerYear", 0, 100_000);
  if (source.allowOffline !== undefined) boolean(source, "allowOffline");
  const updates: string[] = [];
  const values: unknown[] = [];
  const changes: Record<string, unknown> = {};
  const add = (column: keyof KeyRow, value: unknown, publicName: string = column): void => {
    if (key[column] === value) return;
    updates.push(`${column}=?`);
    values.push(value);
    changes[publicName] = value;
  };
  if (source.status !== undefined) {
    const status = string(source, "status", 7);
    if (!(["active", "paused", "revoked"] as string[]).includes(status)) bad("status");
    add("status", status);
  }
  if (source.seats !== undefined) add("seats", key.type === "demo" ? 1 : integer(source, "seats", 1, 100_000));
  if (source.movesPerYear !== undefined) add("moves_per_year", key.type === "demo" ? 0
    : integer(source, "movesPerYear", 0, 100_000), "movesPerYear");
  if (source.updatesUntil !== undefined) add("updates_until", nullableTime(source, "updatesUntil", key.updates_until), "updatesUntil");
  if (source.validUntil !== undefined) add("valid_until", nullableTime(source, "validUntil", key.valid_until), "validUntil");
  if (source.demoScansTotal !== undefined) add("demo_scans_total",
    integer(source, "demoScansTotal", key.demo_scans_used, 1_000_000_000), "demoScansTotal");
  if (source.demoDays !== undefined) add("demo_days", integer(source, "demoDays", 1, 3650), "demoDays");
  if (source.allowOffline !== undefined) add("allow_offline", key.type === "paid"
    && boolean(source, "allowOffline") ? 1 : 0, "allowOffline");
  if (source.allowRepeatDemo !== undefined) add("allow_repeat_demo", boolean(source, "allowRepeatDemo") ? 1 : 0, "allowRepeatDemo");
  if (source.notes !== undefined) add("notes", string(source, "notes", 2000));
  if (source.customer !== undefined) {
    const customer = object(source.customer, "customer");
    const fields = { name: 80, school: 80, email: 254, phone: 40, gstin: 15, billing_name: 80, billing_address: 300 };
    for (const [field, max] of Object.entries(fields)) {
      if (!Object.hasOwn(customer, field)) continue;
      const value = string(customer, field, max);
      if (field === "gstin" && value && !GSTIN.test(value)) bad("customer.gstin");
      add(`customer_${field}` as keyof KeyRow, value, `customer.${field}`);
    }
  }
  if (source.resetMoves === true) add("moves_reset_at", now, "movesResetAt");
  const statements: D1PreparedStatement[] = [];
  if (changes.status === "revoked") {
    const index = updates.indexOf("status=?");
    updates.splice(index, 1);
    values.splice(index, 1);
    statements.push(revokeKeyStatement(env, id, now));
  }
  if (updates.length) {
    updates.push("updated_at=?");
    values.push(now, id);
    statements.push(env.DB.prepare(`UPDATE keys SET ${updates.join(",")} WHERE id=?`).bind(...values));
  }
  statements.push(auditStatement(env, principal, "key.patch", id, changes, now));
  await env.DB.batch(statements);
  return keyDetail(env, id, now);
}

async function convertKey(request: Request, env: Env, principal: AdminPrincipal, id: string, now: number): Promise<Response> {
  const key = await findKeyById(env, id);
  if (!key) throw new ApiError("not_found", 404);
  if (key.type !== "demo") throw new ApiError("not_allowed", 409);
  const source = object(await readJson(request));
  const seats = integer(source, "seats", 1, 100_000)!;
  const updatesUntil = nullableTime(source, "updatesUntil", now + 365 * 86400);
  const validUntil = nullableTime(source, "validUntil", null);
  await env.DB.batch([
    env.DB.prepare(`UPDATE keys SET type='paid',seats=?2,moves_per_year=?3,updates_until=?4,valid_until=?5,
      allow_offline=1,demo_scans_total=NULL,demo_scans_used=0,demo_days=NULL,demo_started_at=NULL,updated_at=?6 WHERE id=?1`)
      .bind(id, seats, Number(env.DEFAULT_MOVES), updatesUntil, validUntil, now),
    auditStatement(env, principal, "key.convert", id, { seats, updatesUntil, validUntil }, now)
  ]);
  return keyDetail(env, id, now);
}

async function replaceKey(env: Env, principal: AdminPrincipal, id: string, now: number): Promise<Response> {
  const old = await findKeyById(env, id);
  if (!old) throw new ApiError("not_found", 404);
  const options: NewKeyOptions = {
    type: old.type, seats: old.seats, movesPerYear: old.moves_per_year, updatesUntil: old.updates_until,
    validUntil: old.valid_until, demoScans: old.demo_scans_total, demoDays: old.demo_days ?? Number(env.DEMO_DAYS),
    allowOffline: old.allow_offline === 1, notes: old.notes,
    customer: { name: old.customer_name, school: old.customer_school, email: old.customer_email, phone: old.customer_phone,
      gstin: old.customer_gstin, billingName: old.customer_billing_name, billingAddress: old.customer_billing_address }
  };
  const made = await makeKey(env, options, now);
  await env.DB.batch([
    insertKeyStatement(env, made.record),
    env.DB.prepare(`UPDATE keys SET allow_repeat_demo=?2,demo_scans_used=?3,demo_started_at=?4 WHERE id=?1`)
      .bind(made.result.id, old.allow_repeat_demo, old.demo_scans_used, old.demo_started_at),
    revokeKeyStatement(env, id, now),
    env.DB.prepare("UPDATE seats SET key_id=?2 WHERE key_id=?1").bind(id, made.result.id),
    env.DB.prepare("UPDATE orders SET key_id=?2,updated_at=?3 WHERE key_id=?1").bind(id, made.result.id, now),
    env.DB.prepare(`
      INSERT INTO audit(actor,action,target_id,at,changes_json) VALUES(?1,'key.replace',?2,?3,?4)
    `)
      .bind(principal.actor, id, now, JSON.stringify({ replacementId: made.result.id }))
  ]);
  return json({ oldKeyId: id, ...made.result });
}

async function pcDetail(env: Env, id: string, url: URL): Promise<Response> {
  const pc = await env.DB.prepare(`SELECT id,fp_uuid,fp_disk,fp_guid,fp_board,is_vm,vm_vendor,demo_used,
    allow_demo_again,first_seen,last_seen,last_app_version,last_os_name,last_os_version,
      last_os_build FROM pcs WHERE id=?1`).bind(id).first();
  if (!pc) throw new ApiError("not_found", 404);
  const limit = queryInteger(url, "limit", 100, 1, 1000);
  const offset = queryInteger(url, "offset", 0, 0, 1_000_000_000);
  const seats = await env.DB.prepare(`SELECT s.key_id,s.install,s.active,s.activated_at,s.deactivated_at,s.last_seen,k.type,k.status
    FROM seats s JOIN keys k ON k.id=s.key_id WHERE s.pc_id=?1 ORDER BY s.last_seen DESC,
      s.id LIMIT ?2 OFFSET ?3`).bind(id, limit + 1, offset).all();
  return json({ pc, seats: seats.results.slice(0, limit), limit, offset,
    next: seats.results.length > limit ? offset + limit : null });
}

async function exportTable(request: Request, env: Env, now: number): Promise<Response> {
  const url = new URL(request.url);
  const table = url.searchParams.get("table");
  const format = url.searchParams.get("format") ?? "json";
  const limit = queryInteger(url, "limit", 500, 1, 1000);
  const offset = queryInteger(url, "offset", 0, 0, 1_000_000_000);
  if (format !== "json" && format !== "csv") bad("format");
  let rows: Record<string, unknown>[];
  if (table === "keys") {
    const result = await env.DB.prepare(`SELECT id,type,origin,status,seats,moves_per_year,updates_until,valid_until,allow_offline,
      allow_repeat_demo,moves_reset_at,customer_name,customer_school,customer_email,customer_phone,customer_gstin,
      customer_billing_name,customer_billing_address,notes,demo_scans_total,
      demo_scans_used,demo_days,demo_started_at,created_at,updated_at,
      CASE WHEN type='paid' THEN MAX(0,moves_per_year-(SELECT COUNT(*) FROM seat_events WHERE key_id=keys.id
        AND event IN ('move','deactivation') AND at>MAX(?1,COALESCE(keys.moves_reset_at,?1)))) ELSE NULL END AS moves_left
      FROM keys ORDER BY created_at,id LIMIT ?2 OFFSET ?3`)
      .bind(now - 365 * 86400, limit + 1, offset).all();
    rows = result.results as Record<string, unknown>[];
  } else if (table === "pcs") {
    const result = await env.DB.prepare(`SELECT id,fp_uuid,fp_disk,fp_guid,fp_board,is_vm,vm_vendor,demo_used,
      allow_demo_again,first_seen,last_seen,last_app_version,last_os_name,last_os_version,
        last_os_build FROM pcs ORDER BY first_seen,id LIMIT ?1 OFFSET ?2`).bind(limit + 1, offset).all();
    rows = result.results as Record<string, unknown>[];
  } else if (table === "seats") {
    rows = (await env.DB.prepare(`
      SELECT key_id,pc_id,install,active,activated_at,deactivated_at,last_seen FROM seats ORDER BY id
      LIMIT ?1 OFFSET ?2
    `).bind(limit + 1, offset).all()).results as Record<string, unknown>[];
  } else if (table === "acceptances") {
    rows = (await env.DB.prepare(`SELECT key_id,pc_id,install,terms_version,privacy_version,
      accepted_at,received_at,institution FROM acceptances ORDER BY id LIMIT ?1 OFFSET ?2`)
      .bind(limit + 1, offset).all()).results as Record<string, unknown>[];
  } else if (table === "usage") {
    rows = (await usageJson(env, 30, now, limit + 1, offset)).map(row => JSON.parse(row));
  } else {
    bad("table");
  }
  const next = rows.length > limit ? offset + limit : null;
  rows = rows.slice(0, limit);
  if (format === "csv") {
    const response = csv(rows);
    if (next !== null) response.headers.set("X-Next-Offset", String(next));
    return response;
  }
  return json({ table, rows, limit, offset, next });
}

export async function handleAdmin(request: Request, env: Env, principal: AdminPrincipal, now: number): Promise<Response> {
  const url = new URL(request.url);
  const path = url.pathname;
  if (["POST", "PUT", "PATCH"].includes(request.method)) object(await readJson(request));
  if (request.method === "GET" && path === "/admin/api/overview") return overview(env, now);
  if (request.method === "GET" && path === "/admin/api/settings") return json({
    downloadUrl: `${env.SITE_ORIGIN}/download/`, demoScans: Number(env.DEMO_SCANS),
    demoVmScans: Number(env.DEMO_VM_SCANS), demoDays: Number(env.DEMO_DAYS), movesPerYear: Number(env.DEFAULT_MOVES)
  });
  if (request.method === "GET" && path === "/admin/api/keys") return listKeys(request, env, now);
  if (request.method === "POST" && path === "/admin/api/keys") {
    const parsed = parseNewKey(object(await readJson(request)), env, now);
    const keys = await createKeys(env, parsed.options, parsed.count, now, (created) => [
      auditStatement(env, principal, "key.create", "bulk",
        { ...parsed.options, count: parsed.count, ids: created.map((key) => key.id) }, now)
    ]);
    return url.searchParams.get("format") === "csv" ? csv(keys as unknown as Record<string, unknown>[]) : json({ keys }, 201);
  }
  const keyMatch = path.match(/^\/admin\/api\/keys\/(k_[0-9A-HJKMNP-TV-Z]{12})$/);
  if (request.method === "GET" && keyMatch) return keyDetail(env, keyMatch[1]!, now, url);
  const revealMatch = path.match(/^\/admin\/api\/keys\/(k_[0-9A-HJKMNP-TV-Z]{12})\/reveal$/);
  if (request.method === "POST" && revealMatch) {
    const key = await findKeyById(env, revealMatch[1]!);
    if (!key) throw new ApiError("not_found", 404);
    await audit(env, principal, "key.reveal", key.id, { revealed: true }, now);
    const normalized = await decryptKey(key.key_enc, env);
    return json({ key: `CRTR-${normalized.slice(0, 5)}-${normalized.slice(5, 10)}-${normalized.slice(10, 15)}-${normalized.slice(15)}` });
  }
  if (request.method === "PATCH" && keyMatch) return patchKey(request, env, principal, keyMatch[1]!, now);
  const convertMatch = path.match(/^\/admin\/api\/keys\/(k_[0-9A-HJKMNP-TV-Z]{12})\/convert$/);
  if (request.method === "POST" && convertMatch) return convertKey(request, env, principal, convertMatch[1]!, now);
  const replaceMatch = path.match(/^\/admin\/api\/keys\/(k_[0-9A-HJKMNP-TV-Z]{12})\/replace$/);
  if (request.method === "POST" && replaceMatch) return replaceKey(env, principal, replaceMatch[1]!, now);
  const seatMatch = path.match(/^\/admin\/api\/keys\/(k_[0-9A-HJKMNP-TV-Z]{12})\/seats\/(p_[0-9A-HJKMNP-TV-Z]{12})\/deactivate$/);
  if (request.method === "POST" && seatMatch) {
    const key = await findKeyById(env, seatMatch[1]!);
    if (!key) throw new ApiError("not_found", 404);
    await deactivateSeat(env, key, seatMatch[2]!, now, false, [
      auditStatement(env, principal, "seat.deactivate", `${key.id}:${seatMatch[2]}`, { admin: true }, now)
    ]);
    return json({ ok: true });
  }
  const pcMatch = path.match(/^\/admin\/api\/pcs\/(p_[0-9A-HJKMNP-TV-Z]{12})$/);
  if (request.method === "GET" && pcMatch) return pcDetail(env, pcMatch[1]!, url);
  const allowDemoMatch = path.match(/^\/admin\/api\/pcs\/(p_[0-9A-HJKMNP-TV-Z]{12})\/allow-demo$/);
  if (request.method === "POST" && allowDemoMatch) {
    if (!(await env.DB.prepare("SELECT 1 AS found FROM pcs WHERE id=?1").bind(allowDemoMatch[1]!).first())) throw new ApiError("not_found",
      404);
    await env.DB.batch([
      env.DB.prepare("UPDATE pcs SET allow_demo_again=1 WHERE id=?1").bind(allowDemoMatch[1]!),
      auditStatement(env, principal, "pc.allow-demo", allowDemoMatch[1]!, { allowDemoAgain: true }, now)
    ]);
    return json({ ok: true });
  }
  if (request.method === "GET" && path === "/admin/api/usage") {
    const days = queryInteger(url, "days", 30, 1, 400);
    const rows = await usageJson(env, days, now);
    return jsonText(`{"days":${days},"serverTime":${now},"usage":[${rows.join(",")}]}`);
  }
  if (request.method === "GET" && path === "/admin/api/releases") {
    const limit = queryInteger(url, "limit", 100, 1, 1000);
    const offset = queryInteger(url, "offset", 0, 0, 1_000_000_000);
    const result = await env.DB.prepare("SELECT * FROM releases_policy ORDER BY version DESC LIMIT ?1 OFFSET ?2")
      .bind(limit + 1, offset).all();
    return json({ releases: result.results.slice(0, limit), limit, offset,
      next: result.results.length > limit ? offset + limit : null });
  }
  if (request.method === "PUT" && path === "/admin/api/releases") {
    const source = object(await readJson(request));
    const version = string(source, "version", 32, { pattern: /^[0-9]+\.[0-9]+\.[0-9]+$/ });
    const state = string(source, "state", 7);
    if (state !== "allowed" && state !== "blocked") bad("state");
    const result = await env.DB.batch([
      env.DB.prepare(`INSERT INTO releases_policy(version,state,updated_at)
        SELECT ?1,?2,?3 WHERE ?2='allowed'
          OR EXISTS(SELECT 1 FROM releases_policy WHERE version=?1 AND state='blocked')
          OR (SELECT COUNT(*) FROM releases_policy WHERE state='blocked')<100
        ON CONFLICT(version) DO UPDATE SET state=excluded.state,updated_at=excluded.updated_at
        RETURNING version`).bind(version, state, now),
      auditStatement(env, principal, "release.put", version, { state }, now, true)
    ]);
    if (result[0]?.results.length !== 1) throw new ApiError("count_too_large", 409);
    return json({ ok: true });
  }
  if (request.method === "GET" && path === "/admin/api/audit") {
    const limit = queryInteger(url, "limit", 100, 1, 1000);
    const offset = queryInteger(url, "offset", 0, 0, 1_000_000_000);
    const result = await env.DB.prepare("SELECT * FROM audit ORDER BY at DESC,id DESC LIMIT ?1 OFFSET ?2").bind(limit, offset).all();
    return json({ audit: result.results, limit, offset });
  }
  if (request.method === "GET" && path === "/admin/api/export") return exportTable(request, env, now);
  throw new ApiError("not_found", 404);
}
