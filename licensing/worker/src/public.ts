import { decryptKey, displayKey, ensureSigningAvailable, normalizeLicenceKey, randomId, signPayload, verifyLease } from "./crypto";
import {
  activeSeat, checkRateLimit, clientIp, findKey, findKeyById, findOrCreatePc, findPc, movesLeft,
  takeSeat, seatStatements, updatePc, deactivateSeat
} from "./db";
import { insertKeyStatement, makeKey } from "./admin";
import { ApiError, json, readJson } from "./http";
import { issueLease } from "./lease";
import { validateTelemetry } from "./telemetry";
import { parseTerms, recordTerms, type TermsAcceptance } from "./acceptance";
import { parseContact } from "./contact";
import type { AppInfo, Env, Fingerprint, KeyRow, OsInfo, PcRow, VmInfo } from "./types";
import { appInfo, bad, boolean, fingerprint, integer, object, osInfo, string, uuid } from "./validation";

interface OnlineCommon {
  install: string;
  fp: Fingerprint;
  vm: VmInfo;
  app: AppInfo;
  os: OsInfo;
  terms: TermsAcceptance | null;
}

function parseCommon(source: Record<string, unknown>): OnlineCommon {
  return {
    install: uuid(source, "install"),
    fp: fingerprint(source), vm: vmInfo(source), app: appInfo(source), os: osInfo(source), terms: parseTerms(source.terms)
  };
}

async function parseOnline(body: unknown): Promise<OnlineCommon & { normalized: string }> {
  const source = object(body);
  return { normalized: await normalizeLicenceKey(source.key), ...parseCommon(source) };
}

function vmInfo(source: Record<string, unknown>): VmInfo {
  const vm = object(source.vm, "vm");
  return { is: boolean(vm, "is"), vendor: string(vm, "vendor", 40) };
}

function checkKeyUsable(key: KeyRow, now: number): void {
  if (key.status === "revoked") throw new ApiError("key_revoked", 403);
  if (key.status === "paused") throw new ApiError("key_paused", 403);
  if (key.valid_until !== null && now >= key.valid_until) throw new ApiError("key_expired", 403);
}

function demoEnded(key: KeyRow, now: number): boolean {
  if (key.type !== "demo" || key.demo_started_at === null) return false;
  const ends = key.demo_started_at + (key.demo_days ?? 0) * 86400;
  return now >= ends || (key.demo_scans_total !== null && key.demo_scans_used >= key.demo_scans_total);
}

async function requireKey(env: Env, normalized: string): Promise<KeyRow> {
  const key = await findKey(env, normalized);
  if (!key) throw new ApiError("key_not_found", 404);
  return key;
}

async function requireMatchedPc(env: Env, fp: Fingerprint): Promise<PcRow> {
  const pc = await findPc(env, fp);
  if (!pc) throw new ApiError("not_activated", 409);
  return pc;
}

export async function activate(request: Request, env: Env, now: number): Promise<Response> {
  await ensureSigningAvailable(env);
  const body = object(await readJson(request));
  const parsed = await parseOnline(body);
  const move = boolean(body, "move", true);
  await checkRateLimit(env, "activate-ip-hour", clientIp(request), 20, 3600, now);
  await checkRateLimit(env, "activate-key-day", parsed.normalized, 50, 86400, now);
  let key = await requireKey(env, parsed.normalized);
  checkKeyUsable(key, now);
  if (move && key.type === "paid") throw new ApiError("release_first", 409);
  let pc = await findOrCreatePc(env, parsed.fp, parsed.vm, now, parsed.app, parsed.os);

  if (key.type === "demo") {
    const usedThisKey = await env.DB.prepare("SELECT 1 AS found FROM seats WHERE key_id=?1 AND pc_id=?2 LIMIT 1").bind(key.id,
      pc.id).first();
    if (pc.demo_used === 1 && !usedThisKey && key.allow_repeat_demo !== 1 && pc.allow_demo_again !== 1) {
      throw new ApiError("demo_used_on_pc", 403);
    }
    if (demoEnded(key, now)) throw new ApiError("demo_ended", 403);
  }

  await takeSeat(env, key, pc, parsed.install, now, parsed.vm.is);
  key = (await env.DB.prepare("SELECT * FROM keys WHERE id=?1").bind(key.id).first<KeyRow>())!;
  pc = await updatePc(env, pc, parsed.fp, now, parsed.vm, parsed.app, parsed.os);
  const lease = await issueLease(env, key, pc, parsed.install, now, false);
  await recordTerms(env, key.id, pc.id, parsed.install, parsed.terms, now);
  return json({ lease });
}

async function renewalIdentity(env: Env, source: Record<string, unknown>, fp: Fingerprint): Promise<{
  key: KeyRow; pc: PcRow; offline: boolean;
}> {
  if (source.lease === undefined) {
    const normalized = await normalizeLicenceKey(source.key);
    return { key: await requireKey(env, normalized), pc: await requireMatchedPc(env, fp), offline: false };
  }
  const proof = await verifyLease(source.lease, env);
  const key = await findKeyById(env, proof.keyId as string);
  if (!key || key.type !== "paid") throw new ApiError("not_allowed", 403);
  const pc = await requireMatchedPc(env, fp);
  if (pc.id !== proof.pcId) throw new ApiError("not_allowed", 403);
  return { key, pc, offline: true };
}

export async function renew(request: Request, env: Env, now: number): Promise<Response> {
  await ensureSigningAvailable(env);
  const source = object(await readJson(request));
  const parsed = parseCommon(source);
  await checkRateLimit(env, "renew-install-day", parsed.install, 30, 86400, now);
  const { key, pc, offline } = await renewalIdentity(env, source, parsed.fp);
  const released = !(await activeSeat(env, key.id, pc.id));
  if (released && key.type !== "paid") throw new ApiError("not_activated", 409);
  // Inactive paid seats receive authenticated cancellation. Transport errors
  // must never cancel a lifetime grant on the client.
  if (key.valid_until !== null && now >= key.valid_until) throw new ApiError("key_expired", 403);
  const updated = await updatePc(env, pc, parsed.fp, now, parsed.vm, parsed.app, parsed.os);
  await env.DB.prepare("UPDATE seats SET install=?3,last_seen=?4 WHERE key_id=?1 AND pc_id=?2 AND active=1").bind(key.id,
    pc.id, parsed.install, now).run();
  const lease = await issueLease(env, key, updated, parsed.install, now, offline, released);
  await recordTerms(env, key.id, pc.id, parsed.install, parsed.terms, now, true);
  return json({ lease });
}

export async function deactivate(request: Request, env: Env, now: number): Promise<Response> {
  const source = object(await readJson(request));
  const normalized = source.lease === undefined ? await normalizeLicenceKey(source.key) : "";
  const install = uuid(source, "install");
  void install;
  const fp = fingerprint(source);
  await checkRateLimit(env, "deactivate-ip-day", clientIp(request), 30, 86400, now);
  let key: KeyRow;
  let pc: PcRow;
  if (source.lease === undefined) {
    // Preserve the existing key-based release checks and rate-limit subject.
    await checkRateLimit(env, "deactivate-key-day", normalized, 10, 86400, now);
    key = await requireKey(env, normalized);
    if (key.type !== "paid") throw new ApiError("not_allowed", 403);
    pc = await requireMatchedPc(env, fp);
  } else {
    ({ key, pc } = await renewalIdentity(env, source, fp));
    await checkRateLimit(env, "deactivate-key-day", await decryptKey(key.key_enc, env), 10, 86400, now);
  }
  const left = await deactivateSeat(env, key, pc.id, now, true);
  await updatePc(env, pc, fp, now);
  return json({ ok: true, movesLeft: left });
}

export async function ticket(request: Request, env: Env, now: number): Promise<Response> {
  await ensureSigningAvailable(env);
  const source = object(await readJson(request));
  const normalized = await normalizeLicenceKey(source.key);
  const install = uuid(source, "install");
  const fp = fingerprint(source);
  const runId = uuid(source, "runId");
  const count = integer(source, "count", 1, 1_000_000_000)!;
  const key = await requireKey(env, normalized);
  await checkRateLimit(env, "ticket-key-hour", key.id, 600, 3600, now);
  checkKeyUsable(key, now);
  if (key.type !== "demo") throw new ApiError("not_allowed", 403);
  if (count > Number(env.DEMO_MAX_TICKET)) throw new ApiError("count_too_large", 400);
  if (key.demo_started_at === null || now >= key.demo_started_at + (key.demo_days ?? 0) * 86400) throw new ApiError("demo_ended", 403);
  const pc = await requireMatchedPc(env, fp);
  if (!(await activeSeat(env, key.id, pc.id))) throw new ApiError("not_activated", 409);

  const ticketId = randomId("t_");
  const expires = now + 6 * 3600;
  const results = await env.DB.batch([
    env.DB.prepare(`UPDATE keys SET demo_scans_used=demo_scans_used+?1,updated_at=?3
      WHERE id=?2 AND type='demo' AND status='active'
      AND (valid_until IS NULL OR valid_until>?3) AND ?3<demo_started_at+demo_days*86400
      AND EXISTS(SELECT 1 FROM seats WHERE key_id=?2 AND pc_id=?4 AND active=1)
      AND demo_scans_total IS NOT NULL AND demo_scans_used+?1<=demo_scans_total
      RETURNING demo_scans_total-demo_scans_used AS scans_left`).bind(count, key.id, now, pc.id),
    env.DB.prepare(`INSERT INTO tickets(id,key_id,pc_id,run_id,granted,created_at,expires_at)
      SELECT ?1,?2,?3,?4,?5,?6,?7 WHERE changes()=1`).bind(ticketId, key.id, pc.id, runId, count, now, expires)
  ]);
  const scansLeft = (results[0]?.results?.[0] as { scans_left?: number } | undefined)?.scans_left;
  if (typeof scansLeft !== "number") {
    const currentKey = await requireKey(env, normalized);
    checkKeyUsable(currentKey, now);
    if (currentKey.type !== "demo") throw new ApiError("not_allowed", 403);
    if (currentKey.demo_started_at === null
      || now >= currentKey.demo_started_at + currentKey.demo_days! * 86400) throw new ApiError("demo_ended", 403);
    if (!(await activeSeat(env, key.id, pc.id))) throw new ApiError("not_activated", 409);
    const current = await env.DB.prepare("SELECT demo_scans_total-demo_scans_used AS scans_left FROM keys WHERE id=?1")
    .bind(key.id)
    .first<{ scans_left: number }>();
    throw new ApiError("no_scans_left", 409, { scansLeft: Math.max(0, current?.scans_left ?? 0) });
  }
  const updated = await updatePc(env, pc, fp, now);
  await env.DB.prepare("UPDATE seats SET install=?3,last_seen=?4 WHERE key_id=?1 AND pc_id=?2 AND active=1").bind(key.id,
    pc.id, install, now).run();
  const envelope = await signPayload({
    aud: "crator", demoEndsAt: key.demo_started_at + (key.demo_days ?? 0) * 86400,
    expires, granted: count, keyId: key.id, pcId: updated.id, runId, scansLeft,
    serverTime: now, t: "ticket", ticketId, v: 1
  }, env);
  return json({ ticket: envelope });
}

interface TicketRow {
  id: string; key_id: string; pc_id: string; run_id: string; granted: number; expires_at: number;
  sealed: number; used: number | null; digest: string | null; seal_envelope: string | null;
}

export async function seal(request: Request, env: Env, now: number): Promise<Response> {
  await ensureSigningAvailable(env);
  const source = object(await readJson(request));
  const normalized = await normalizeLicenceKey(source.key);
  const install = uuid(source, "install");
  const fp = fingerprint(source);
  const ticketId = string(source, "ticketId", 14, { min: 14, pattern: /^t_[0-9A-HJKMNP-TV-Z]{12}$/ });
  const runId = uuid(source, "runId");
  const used = integer(source, "used", 0, 100000)!;
  const digest = string(source, "digest", 64, { min: 64, pattern: /^[0-9a-f]{64}$/ });
  const key = await requireKey(env, normalized);
  await checkRateLimit(env, "seal-key-hour", key.id, 1200, 3600, now);
  if (key.type !== "demo") throw new ApiError("not_allowed", 403);
  const pc = await requireMatchedPc(env, fp);
  const stored = await env.DB.prepare("SELECT * FROM tickets WHERE id=?1").bind(ticketId).first<TicketRow>();
  if (!stored || now > stored.expires_at + 30 * 86400) throw new ApiError("ticket_not_found", 404);
  if (stored.key_id !== key.id || stored.pc_id !== pc.id || stored.run_id !== runId) throw new ApiError("ticket_mismatch", 409);
  if (used > stored.granted) bad("used");
  if (stored.sealed === 1) {
    if (stored.used !== used || stored.digest !== digest) throw new ApiError("seal_mismatch", 409);
    await updatePc(env, pc, fp, now);
    await env.DB.prepare("UPDATE seats SET install=?3,last_seen=?4 WHERE key_id=?1 AND pc_id=?2 AND active=1").bind(key.id,
      pc.id, install, now).run();
    return json({ seal: JSON.parse(stored.seal_envelope!) });
  }
  const envelope = await signPayload({
    aud: "crator", digest, keyId: key.id, pcId: pc.id, runId, sealedAt: now,
    serverTime: now, t: "seal", ticketId, used, v: 1
  }, env);
  const serialized = JSON.stringify(envelope);
  const refund = stored.granted - used;
  const results = await env.DB.batch([
    env.DB.prepare(`UPDATE tickets SET sealed=1,used=?2,digest=?3,sealed_at=?4,seal_envelope=?5
      WHERE id=?1 AND sealed=0 RETURNING id`).bind(ticketId, used, digest, now, serialized),
    env.DB.prepare(`
      UPDATE keys SET demo_scans_used=demo_scans_used-?2,updated_at=?3 WHERE id=?1 AND changes()=1
    `)
      .bind(key.id, refund, now)
  ]);
  if ((results[0]?.meta.changes ?? 0) !== 1) {
    const raced = await env.DB.prepare("SELECT * FROM tickets WHERE id=?1").bind(ticketId).first<TicketRow>();
    if (!raced || raced.used !== used || raced.digest !== digest) throw new ApiError("seal_mismatch", 409);
    await updatePc(env, pc, fp, now);
    await env.DB.prepare("UPDATE seats SET install=?3,last_seen=?4 WHERE key_id=?1 AND pc_id=?2 AND active=1").bind(key.id,
      pc.id, install, now).run();
    return json({ seal: JSON.parse(raced.seal_envelope!) });
  }
  await updatePc(env, pc, fp, now);
  await env.DB.prepare("UPDATE seats SET install=?3,last_seen=?4 WHERE key_id=?1 AND pc_id=?2 AND active=1").bind(key.id,
    pc.id, install, now).run();
  return json({ seal: envelope });
}

export async function telemetry(request: Request, env: Env, now: number): Promise<Response> {
  const source = object(await readJson(request, 64 * 1024));
  const install = uuid(source, "install");
  if (!Array.isArray(source.reports) || source.reports.length > 31) bad("reports");
  await checkRateLimit(env, "telemetry-ip-day", clientIp(request), 200, 86400, now);
  const today = new Date(now * 1000).toISOString().slice(0, 10);
  const oldest = new Date((now - 40 * 86400) * 1000).toISOString().slice(0, 10);
  for (let index = 0; index < source.reports.length; index += 1) {
    const report = source.reports[index];
    const error = validateTelemetry(report, undefined, undefined, `reports[${index}]`);
    if (error) throw new ApiError("bad_request", 400, { field: error });
    const day = (report as { day: string }).day;
    const parsedDay = Date.parse(`${day}T00:00:00Z`);
    if (day > today || day < oldest || Number.isNaN(parsedDay) || new Date(parsedDay).toISOString().slice(0, 10) !== day) {
      throw new ApiError("bad_request", 400, { field: `reports[${index}].day` });
    }
  }
  const seat = await env.DB.prepare("SELECT key_id FROM seat_installs WHERE install=?1 ORDER BY last_seen DESC,key_id LIMIT 1")
    .bind(install)
    .first<{ key_id: string }>();
  if (!seat) return json({ ok: true, accepted: 0 });
  await checkRateLimit(env, "telemetry-install-day", install, 20, 86400, now);
  const cf = request.cf as IncomingRequestCfProperties | undefined;
  const country = typeof cf?.country === "string" ? cf.country.slice(0, 8) : "";
  const regionValue = (cf as unknown as { region?: unknown } | undefined)?.region;
  const region = typeof regionValue === "string" ? regionValue.slice(0, 80) : "";
  if (source.reports.length) {
    await env.DB.prepare(`INSERT INTO telemetry_daily(install,day,key_id,country,region,report_json,received_at)
      SELECT ?1,json_extract(value,'$.day'),?2,?3,?4,value,?6 FROM json_each(?5) WHERE 1
      ON CONFLICT(install,day) DO UPDATE SET key_id=excluded.key_id,country=excluded.country,
        region=excluded.region,report_json=excluded.report_json,received_at=excluded.received_at`)
      .bind(install, seat.key_id, country, region, JSON.stringify(source.reports), now).run();
  }
  return json({ ok: true, accepted: source.reports.length });
}

export async function offlineActivate(request: Request, env: Env, now: number): Promise<Response> {
  await ensureSigningAvailable(env);
  const source = object(await readJson(request));
  const normalized = await normalizeLicenceKey(source.key);
  const install = uuid(source, "install");
  const fp = fingerprint(source);
  const nonce = string(source, "nonce", 128, { min: 8, pattern: /^[A-Za-z0-9_-]+$/ });
  void nonce;
  const app = appInfo(source);
  const terms = parseTerms(source.terms);
  await checkRateLimit(env, "offline-ip-day", clientIp(request), 20, 86400, now);
  const key = await requireKey(env, normalized);
  checkKeyUsable(key, now);
  if (key.type !== "paid" || key.allow_offline !== 1) throw new ApiError("not_allowed", 403);
  const vm: VmInfo = { is: false, vendor: "" };
  let pc = await findOrCreatePc(env, fp, vm, now, app);
  await takeSeat(env, key, pc, install, now);
  pc = await updatePc(env, pc, fp, now, undefined, app);
  const lease = await issueLease(env, key, pc, install, now, true);
  await recordTerms(env, key.id, pc.id, install, terms, now);
  return json({ lease });
}

async function resumableDemo(env: Env, pcId: string, now: number): Promise<KeyRow | null> {
  return env.DB.prepare(`SELECT k.* FROM keys k JOIN seats s ON s.key_id=k.id
    WHERE s.pc_id=?1 AND s.active=1 AND k.type='demo' AND k.status='active'
      AND (k.valid_until IS NULL OR k.valid_until>?2)
      AND ?2<k.demo_started_at+k.demo_days*86400 AND k.demo_scans_used<k.demo_scans_total
    ORDER BY k.created_at DESC,k.id LIMIT 1`).bind(pcId, now).first<KeyRow>();
}

export async function startDemo(request: Request, env: Env, now: number): Promise<Response> {
  await ensureSigningAvailable(env);
  const body = object(await readJson(request));
  const parsed = parseCommon(body);
  if (!parsed.terms) bad("terms");
  const contact = parseContact(body.contact);
  await checkRateLimit(env, "demo-start-ip-day", clientIp(request), 10, 86400, now);
  let pc = await findOrCreatePc(env, parsed.fp, parsed.vm, now, parsed.app, parsed.os);
  let key = await resumableDemo(env, pc.id, now);
  if (!key) {
    if (pc.demo_used === 1 && pc.allow_demo_again === 0) throw new ApiError("demo_used_on_pc", 403);
    const cap = Number(env.DEMO_STARTS_PER_DAY ?? "300");
    const count = await env.DB.prepare("SELECT COUNT(*) AS n FROM keys WHERE origin='app' AND created_at>?1")
      .bind(now - 86400).first<{ n: number }>();
    if ((count?.n ?? 0) >= cap) {
      // A concurrent start can fill the cap between the resume and count reads.
      key = await resumableDemo(env, pc.id, now);
      if (!key) throw new ApiError("demo_busy", 503);
    }
    if (!key) {
      const made = await makeKey(env, {
        type: "demo", seats: 1, movesPerYear: 0, updatesUntil: null, validUntil: null,
        demoScans: null, demoDays: Number(env.DEMO_DAYS), allowOffline: false, notes: "",
        customer: { name: contact.name, school: parsed.terms.institution.slice(0, 80), email: contact.email,
          phone: contact.phone, gstin: contact.gstin, billingName: contact.billingName, billingAddress: contact.billingAddress }
      }, now);
      // Key insertion, eligibility, allowance consumption and seating share one
      // serialized D1 transaction. A competing request resumes its winner.
      await env.DB.batch([
        insertKeyStatement(env, made.record, { pcId: pc.id, cap }),
        ...seatStatements(env, made.result, pc, parsed.install, now, parsed.vm.is),
        env.DB.prepare("DELETE FROM keys WHERE id=?1 AND NOT EXISTS(SELECT 1 FROM seats WHERE key_id=?1)")
          .bind(made.result.id)
      ]);
      key = await resumableDemo(env, pc.id, now);
      if (!key) {
        pc = (await env.DB.prepare("SELECT * FROM pcs WHERE id=?1").bind(pc.id).first<PcRow>())!;
        if (pc.demo_used === 1 && pc.allow_demo_again === 0) throw new ApiError("demo_used_on_pc", 403);
        throw new ApiError("demo_busy", 503);
      }
    }
  }
  pc = await updatePc(env, pc, parsed.fp, now, parsed.vm, parsed.app, parsed.os);
  await env.DB.batch([
    env.DB.prepare("UPDATE seats SET install=?3,last_seen=?4 WHERE key_id=?1 AND pc_id=?2 AND active=1")
      .bind(key.id, pc.id, parsed.install, now),
    // The latest details from the demo form (a resumed demo keeps the newest ones).
    env.DB.prepare(`UPDATE keys SET customer_name=?2,customer_school=?3,customer_email=?4,customer_phone=?5,
      customer_gstin=?6,customer_billing_name=?7,customer_billing_address=?8,updated_at=?9 WHERE id=?1`)
      .bind(key.id, contact.name, parsed.terms.institution.slice(0, 80), contact.email, contact.phone, contact.gstin,
        contact.billingName, contact.billingAddress, now)
  ]);
  const normalized = await decryptKey(key.key_enc, env);
  const display = displayKey(normalized);
  const lease = await issueLease(env, key, pc, parsed.install, now, false);
  await recordTerms(env, key.id, pc.id, parsed.install, parsed.terms, now, true);
  return json({ key: display, lease });
}
