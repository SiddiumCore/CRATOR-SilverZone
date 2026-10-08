import { beforeEach, describe, expect, it, vi } from "vitest";
import { env, SELF } from "cloudflare:test";
import worker from "../src/index";
import { b64url, fromB64, generateLicenceKey, hmacHex, normalizeLicenceKey, signPayload } from "../src/crypto";
import { checkRateLimit, cleanup, findPc } from "../src/db";
import { readJson } from "../src/http";
import { telemetrySchema, validateTelemetry } from "../src/telemetry";
import type { Env } from "../src/types";
import keys from "../../../tests/fixtures/licensing/keys_TEST_licence.json";
import { APP, FP_A, FP_B, INSTALL_A, INSTALL_B, NOW, RUN_A, VALID_REPORT, admin, clearDatabase, createKey, decodeEnvelope, onlineBody, request } from "./helpers";

const FP_C = { uuid: "0123456789abcdef0123456789abcdef", disk: "123456789abcdef0123456789abcdef0", guid: "23456789abcdef0123456789abcdef01", board: "3456789abcdef0123456789abcdef012" };
const INSTALL_C = "123e4567-e89b-42d3-a456-426614174002";
const ticketBody = (key: string, count = 60, runId = RUN_A) => ({ key, install: INSTALL_A, fp: FP_A, runId, count });
const sealBody = (key: string, ticketId: string, used = 40) => ({ key, install: INSTALL_A, fp: FP_A, ticketId, runId: RUN_A, used, digest: "a".repeat(64) });
async function row(sql: string, ...values: unknown[]): Promise<any> { return env.DB.prepare(sql).bind(...values).first(); }
async function error(response: Response, status: number, code: string): Promise<any> {
  expect(response.status).toBe(status);
  expect(response.headers.get("Content-Type")).toContain("application/json");
  const body = await response.json<any>();
  expect(body).toMatchObject({ error: code, message: expect.any(String) });
  return body;
}
async function activateDemo(scans = 100): Promise<{ id: string; key: string; ticketId: string }> {
  const key = await createKey("demo", { demoScans: scans });
  expect((await request("/v1/activate", onlineBody(key.key))).status).toBe(200);
  const response = await request("/v1/demo/ticket", ticketBody(key.key));
  expect(response.status).toBe(200);
  return { ...key, ticketId: decodeEnvelope((await response.json<any>()).ticket).ticketId };
}

// Hold the first two matching reads after SQLite returns, forcing stale reads
// deterministically while all writes still execute against the real workerd D1.
function gateReads(fragment: string): Env {
  let arrivals = 0;
  let release!: () => void;
  const barrier = new Promise<void>(resolve => { release = resolve; });
  const wrap = (statement: D1PreparedStatement, sql: string): D1PreparedStatement => new Proxy(statement, {
    get(target, name) {
      if (name === "bind") return (...values: unknown[]) => wrap(target.bind(...values), sql);
      if ((name === "first" || name === "all") && sql.includes(fragment)) return async (...args: unknown[]) => {
        const result = await (target[name] as (...args: unknown[]) => Promise<unknown>).apply(target, args);
        if (arrivals++ < 2) { if (arrivals === 2) release(); await barrier; }
        return result;
      };
      const value = Reflect.get(target, name);
      return typeof value === "function" ? value.bind(target) : value;
    }
  });
  return { ...(env as Env), DB: new Proxy(env.DB, { get(target, name) {
    if (name === "prepare") return (sql: string) => wrap(target.prepare(sql), sql);
    const value = Reflect.get(target, name);
    return typeof value === "function" ? value.bind(target) : value;
  } }) };
}
function direct(path: string, body: unknown, workerEnv: Env, host = "api.test"): Promise<Response> {
  return worker.fetch!(new Request(`https://${host}${path}`, { method: "POST", headers: { "Content-Type": "application/json", "X-Test-Now": String(NOW), "X-Dev-Admin": "owner@test.invalid" }, body: JSON.stringify(body) }), workerEnv);
}

beforeEach(clearDatabase);

describe("atomic rights and credits", () => {
  it("rejects a changed digest on a sealed ticket without another refund", async () => {
    const key = await activateDemo();
    expect((await request("/v1/demo/seal", sealBody(key.key, key.ticketId))).status).toBe(200);
    await error(await request("/v1/demo/seal", { ...sealBody(key.key, key.ticketId), digest: "b".repeat(64) }), 409, "seal_mismatch");
    expect((await row("SELECT demo_scans_used FROM keys WHERE id=?1", key.id)).demo_scans_used).toBe(40);
    expect((await row("SELECT digest FROM tickets WHERE id=?1", key.ticketId)).digest).toBe("a".repeat(64));
  });

  it.each([0, -1, 1.5, "1", null])("refuses invalid ticket count=%s before spending", async count => {
    const key = await activateDemo();
    await error(await request("/v1/demo/ticket", { ...ticketBody(key.key), count }), 400, "bad_request");
    expect((await row("SELECT demo_scans_used FROM keys WHERE id=?1", key.id)).demo_scans_used).toBe(60);
  });
  it("deduplicates a PC and enforces one-demo history after deliberately concurrent stale PC reads", async () => {
    const a = await createKey("demo"), b = await createKey("demo");
    const gated = gateReads("SELECT * FROM pcs WHERE");
    const responses = await Promise.all([direct("/v1/activate", onlineBody(a.key), gated), direct("/v1/activate", onlineBody(b.key, FP_A, INSTALL_B), gated)]);
    expect(responses.map(r => r.status).sort()).toEqual([200, 403]);
    expect((await row("SELECT COUNT(*) AS n FROM pcs")).n).toBe(1);
    expect((await row("SELECT COUNT(*) AS n FROM seats WHERE active=1")).n).toBe(1);
  });

  it.each(["move", "deactivation"])("enforces the final move allowance after deliberately stale %s budget reads", async kind => {
    const key = await createKey("paid", { movesPerYear: 1, seats: kind === "move" ? 1 : 2 });
    await request("/v1/activate", onlineBody(key.key));
    if (kind === "deactivation") await request("/v1/activate", onlineBody(key.key, FP_B, INSTALL_B));
    const gated = gateReads("SELECT COUNT(*) AS count FROM seat_events");
    const responses = kind === "move"
      ? await Promise.all([direct("/v1/activate", { ...onlineBody(key.key, FP_B, INSTALL_B), move: true }, gated), direct("/v1/activate", { ...onlineBody(key.key, FP_C, INSTALL_C), move: true }, gated)])
      : await Promise.all([direct("/v1/deactivate", { key: key.key, install: INSTALL_A, fp: FP_A }, gated), direct("/v1/deactivate", { key: key.key, install: INSTALL_B, fp: FP_B }, gated)]);
    expect(responses.map(r => r.status).sort()).toEqual([200, 409]);
    expect((await row("SELECT COUNT(*) AS n FROM seat_events WHERE event IN ('move','deactivation')")).n).toBe(1);
    expect((await row("SELECT COUNT(*) AS n FROM seats WHERE active=1")).n).toBe(1);
  });

  it.each(["paused", "revoked", "deactivated"])("does not grant a ticket when the key or seat becomes %s immediately before spending", async state => {
    const key = await activateDemo();
    const workerEnv = { ...(env as Env), DB: new Proxy(env.DB, { get(target, name) {
      if (name === "batch") return async (statements: D1PreparedStatement[]) => {
        if (state === "deactivated") await target.prepare("UPDATE seats SET active=0 WHERE key_id=?1").bind(key.id).run();
        else await target.prepare("UPDATE keys SET status=?1 WHERE id=?2").bind(state, key.id).run();
        return target.batch(statements);
      };
      const value = Reflect.get(target, name); return typeof value === "function" ? value.bind(target) : value;
    } }) };
    await error(await direct("/v1/demo/ticket", ticketBody(key.key, 1, INSTALL_B), workerEnv), state === "deactivated" ? 409 : 403, state === "deactivated" ? "not_activated" : `key_${state}`);
    expect((await row("SELECT demo_scans_used FROM keys WHERE id=?1", key.id)).demo_scans_used).toBe(60);
    expect((await row("SELECT COUNT(*) AS n FROM tickets")).n).toBe(1);
  });
  it.each(["paid", "demo"] as const)("allows exactly one racing first activation of a one-seat %s key", async (type) => {
    const key = await createKey(type);
    const responses = await Promise.all([request("/v1/activate", onlineBody(key.key)), request("/v1/activate", onlineBody(key.key, FP_B, INSTALL_B))]);
    expect(responses.map(r => r.status).sort()).toEqual([200, 409]);
    const winner = responses.find(r => r.status === 200)!;
    const lease = decodeEnvelope((await winner.json<any>()).lease);
    const seat = await row("SELECT * FROM seats WHERE active=1");
    expect(seat.pc_id).toBe(lease.pcId);
    expect((await row("SELECT COUNT(*) AS n FROM seats WHERE active=1")).n).toBe(1);
    expect((await row("SELECT COUNT(*) AS n FROM seat_events WHERE event='activation'")).n).toBe(1);
    if (type === "demo") {
      expect((await row("SELECT demo_started_at,demo_scans_total FROM keys WHERE id=?1", key.id))).toEqual({ demo_started_at: NOW, demo_scans_total: 10000 });
      expect((await row("SELECT COUNT(*) AS n FROM pcs WHERE demo_used=1")).n).toBe(1);
    }
  });

  it("prevents concurrent different demo keys from farming the same new PC", async () => {
    const a = await createKey("demo"), b = await createKey("demo");
    const responses = await Promise.all([request("/v1/activate", onlineBody(a.key)), request("/v1/activate", onlineBody(b.key, FP_A, INSTALL_B))]);
    expect(responses.map(r => r.status).sort()).toEqual([200, 403]);
    await error(responses.find(r => r.status === 403)!, 403, "demo_used_on_pc");
    expect((await row("SELECT COUNT(*) AS n FROM pcs")).n).toBe(1);
    expect((await row("SELECT COUNT(*) AS n FROM seats WHERE active=1")).n).toBe(1);
  });

  it("prevents racing moves from oversubscribing seats or exceeding the annual allowance", async () => {
    const key = await createKey("paid", { movesPerYear: 1 });
    await request("/v1/activate", onlineBody(key.key));
    const responses = await Promise.all([request("/v1/activate", { ...onlineBody(key.key, FP_B, INSTALL_B), move: true }), request("/v1/activate", { ...onlineBody(key.key, FP_C, INSTALL_C), move: true })]);
    expect(responses.map(r => r.status).sort()).toEqual([200, 409]);
    await error(responses.find(r => r.status === 409)!, 409, "no_moves_left");
    expect((await row("SELECT COUNT(*) AS n FROM seats WHERE active=1")).n).toBe(1);
    expect((await row("SELECT COUNT(*) AS n FROM seat_events WHERE event='move'")).n).toBe(1);
  });

  it("counts a concurrent duplicate deactivation only once", async () => {
    const key = await createKey("paid", { movesPerYear: 1 });
    await request("/v1/activate", onlineBody(key.key));
    const body = { key: key.key, install: INSTALL_A, fp: FP_A };
    const responses = await Promise.all([request("/v1/deactivate", body), request("/v1/deactivate", body)]);
    expect(responses.map(r => r.status).sort()).toEqual([200, 409]);
    expect((await row("SELECT COUNT(*) AS n FROM seat_events WHERE event='deactivation'")).n).toBe(1);
  });

  it("returns identical bytes when a seal races itself and refunds exactly once", async () => {
    const key = await activateDemo();
    const responses = await Promise.all([request("/v1/demo/seal", sealBody(key.key, key.ticketId)), request("/v1/demo/seal", sealBody(key.key, key.ticketId))]);
    expect(responses.map(r => r.status)).toEqual([200, 200]);
    expect(await responses[0]!.text()).toBe(await responses[1]!.text());
    expect((await row("SELECT demo_scans_used FROM keys WHERE id=?1", key.id)).demo_scans_used).toBe(40);
    expect((await row("SELECT sealed,used FROM tickets WHERE id=?1", key.ticketId))).toEqual({ sealed: 1, used: 40 });
  });

  it("allows only one of racing contradictory seals to refund", async () => {
    const key = await activateDemo();
    const responses = await Promise.all([request("/v1/demo/seal", sealBody(key.key, key.ticketId, 0)), request("/v1/demo/seal", sealBody(key.key, key.ticketId, 60))]);
    expect(responses.map(r => r.status).sort()).toEqual([200, 409]);
    await error(responses.find(r => r.status === 409)!, 409, "seal_mismatch");
    const ticket = await row("SELECT used FROM tickets WHERE id=?1", key.ticketId);
    expect((await row("SELECT demo_scans_used FROM keys WHERE id=?1", key.id)).demo_scans_used).toBe(ticket.used);
  });

  it.each([-1, 61, 1.5, "1", null])("refuses invalid seal used=%s without refunding", async (used) => {
    const key = await activateDemo();
    await error(await request("/v1/demo/seal", { ...sealBody(key.key, key.ticketId), used }), 400, "bad_request");
    expect((await row("SELECT demo_scans_used FROM keys WHERE id=?1", key.id)).demo_scans_used).toBe(60);
    expect((await row("SELECT sealed FROM tickets WHERE id=?1", key.ticketId)).sealed).toBe(0);
  });

  it("refuses another key, another run and unknown ticket identities", async () => {
    const key = await activateDemo();
    const other = await createKey("demo");
    await error(await request("/v1/demo/seal", sealBody(other.key, key.ticketId)), 409, "ticket_mismatch");
    await error(await request("/v1/demo/seal", { ...sealBody(key.key, key.ticketId), runId: INSTALL_B }), 409, "ticket_mismatch");
    await error(await request("/v1/demo/seal", sealBody(key.key, "t_000000000000")), 404, "ticket_not_found");
    expect((await row("SELECT demo_scans_used FROM keys WHERE id=?1", key.id)).demo_scans_used).toBe(60);
  });

  it("permits late seals through the 30-day boundary but never after it", async () => {
    const key = await activateDemo();
    const expires = (await row("SELECT expires_at FROM tickets WHERE id=?1", key.ticketId)).expires_at;
    expect((await request("/v1/demo/seal", sealBody(key.key, key.ticketId), { headers: { "X-Test-Now": String(expires + 30 * 86400) } })).status).toBe(200);
    await error(await request("/v1/demo/seal", sealBody(key.key, key.ticketId), { headers: { "X-Test-Now": String(expires + 30 * 86400 + 1) } }), 404, "ticket_not_found");
  });

  it("updates PC parts and seat freshness on an idempotent seal repeat without changing its bytes", async () => {
    const key = await activateDemo();
    const first = await (await request("/v1/demo/seal", sealBody(key.key, key.ticketId))).text();
    const next = await request("/v1/demo/seal", { ...sealBody(key.key, key.ticketId), fp: { ...FP_A, disk: FP_B.disk } }, { headers: { "X-Test-Now": String(NOW + 1) } });
    expect(await next.text()).toBe(first);
    expect((await row("SELECT last_seen FROM seats")).last_seen).toBe(NOW + 1);
    expect((await row("SELECT fp_disk,last_seen FROM pcs"))).toEqual({ fp_disk: FP_B.disk, last_seen: NOW + 1 });
  });

  it.each(["paused", "revoked"])("refuses tickets for %s keys without spending", async status => {
    const key = await activateDemo();
    await admin(`/admin/api/keys/${key.id}`, { status }, "PATCH");
    await error(await request("/v1/demo/ticket", ticketBody(key.key, 1)), 403, `key_${status}`);
    expect((await row("SELECT demo_scans_used FROM keys WHERE id=?1", key.id)).demo_scans_used).toBe(60);
  });

  it("refuses ticket and activation at the exact demo end and rejects lowering total below used", async () => {
    const key = await activateDemo();
    const headers = { "X-Test-Now": String(NOW + 7 * 86400) };
    await error(await request("/v1/demo/ticket", ticketBody(key.key, 1), { headers }), 403, "demo_ended");
    await error(await request("/v1/activate", onlineBody(key.key), { headers }), 403, "demo_ended");
    await error(await admin(`/admin/api/keys/${key.id}`, { demoScansTotal: 59 }, "PATCH"), 400, "bad_request");
    expect((await row("SELECT demo_scans_total,demo_scans_used FROM keys WHERE id=?1", key.id))).toEqual({ demo_scans_total: 100, demo_scans_used: 60 });
  });
});

describe("demo identity and lease details", () => {
  it("uses all four partial fingerprint indexes for candidate lookup", async () => {
    let query = "";
    const captured = { ...(env as Env), DB: new Proxy(env.DB, { get(target, name) {
      if (name === "prepare") return (sql: string) => { query = sql; return target.prepare(sql); };
      const value = Reflect.get(target, name); return typeof value === "function" ? value.bind(target) : value;
    } }) };
    await findPc(captured, FP_A);
    const plan = await env.DB.prepare(`EXPLAIN QUERY PLAN ${query}`).bind(FP_A.uuid, FP_A.disk, FP_A.guid, FP_A.board).all<{ detail: string }>();
    for (const field of ["uuid", "disk", "guid", "board"]) expect(plan.results.map(r => r.detail).join(" ")).toContain(`pcs_fp_${field}_idx`);
  });
  it("retains both learned parts when two sparse renewals race from stale PC snapshots", async () => {
    const key = await createKey("paid");
    const initial = { uuid: FP_A.uuid, disk: FP_A.disk, guid: "", board: "" };
    await request("/v1/activate", onlineBody(key.key, initial));
    const gated = gateReads("SELECT * FROM pcs WHERE");
    const responses = await Promise.all([
      direct("/v1/renew", onlineBody(key.key, { ...initial, guid: FP_A.guid }), gated),
      direct("/v1/renew", onlineBody(key.key, { ...initial, board: FP_A.board }), gated)
    ]);
    expect(responses.map(r => r.status)).toEqual([200, 200]);
    expect((await row("SELECT fp_uuid,fp_disk,fp_guid,fp_board FROM pcs"))).toEqual({ fp_uuid: FP_A.uuid, fp_disk: FP_A.disk, fp_guid: FP_A.guid, fp_board: FP_A.board });
  });
  it("applies the first-activation VM scan limit even when the PC was previously recorded as physical", async () => {
    const paid = await createKey("paid");
    await request("/v1/activate", onlineBody(paid.key));
    const demo = await createKey("demo");
    const response = await request("/v1/activate", { ...onlineBody(demo.key), vm: { is: true, vendor: "KVM" } });
    expect(decodeEnvelope((await response.json<any>()).lease).demo.scansTotal).toBe(1000);
  });
  it("rejects a second demo using exactly two matching parts but accepts a guid-only clone", async () => {
    const first = await createKey("demo");
    await request("/v1/activate", onlineBody(first.key));
    const second = await createKey("demo");
    const two = { ...FP_B, uuid: FP_A.uuid, disk: FP_A.disk };
    await error(await request("/v1/activate", onlineBody(second.key, two, INSTALL_B)), 403, "demo_used_on_pc");
    const clone = { ...FP_B, guid: FP_A.guid };
    expect((await request("/v1/activate", onlineBody(second.key, clone, INSTALL_B))).status).toBe(200);
    expect((await row("SELECT COUNT(*) AS n FROM pcs")).n).toBe(2);
    expect((await row("SELECT COUNT(*) AS n FROM seats WHERE active=1")).n).toBe(2);
  });

  it("rejects all-empty fingerprints and treats valid placeholder-looking hashes as opaque hashes", async () => {
    const key = await createKey("paid");
    await error(await request("/v1/activate", onlineBody(key.key, { uuid: "", disk: "", guid: "", board: "" })), 400, "bad_request");
    const fp = { uuid: "0".repeat(32), disk: "f".repeat(32), guid: "", board: "" };
    expect((await request("/v1/activate", onlineBody(key.key, fp))).status).toBe(200);
    expect((await findPc(env as Env, fp))?.fp_uuid).toBe(fp.uuid);
    await error(await request("/v1/renew", onlineBody(key.key, { uuid: "", disk: "", guid: "", board: "" })), 400, "bad_request");
  });

  it("keeps explicit admin demoScans on VM first activation and signs all demo fields", async () => {
    const key = await createKey("demo", { demoScans: 4321, demoDays: 3 });
    const response = await request("/v1/activate", { ...onlineBody(key.key), vm: { is: true, vendor: "QEMU" } });
    const lease = decodeEnvelope((await response.json<any>()).lease);
    expect(lease.demo).toEqual({ startedAt: NOW, endsAt: NOW + 3 * 86400, scansTotal: 4321, scansLeft: 4321, vm: true });
    expect(lease.features).toEqual({ evaluateAny: false, exportTemplates: false, ai: true, watermark: true });
    expect(lease.updatesUntil).toBeNull();
    expect(lease.expires).toBe(NOW + 3 * 86400);
  });

  it("selects the PC with the most equal parts then the most recent match", async () => {
    const key = await createKey("paid", { seats: 2 });
    await request("/v1/activate", onlineBody(key.key));
    await request("/v1/activate", onlineBody(key.key, FP_B, INSTALL_B));
    await env.DB.prepare("UPDATE pcs SET fp_uuid=?1,fp_disk=?2,last_seen=?3 WHERE fp_board=?4").bind(FP_A.uuid, FP_A.disk, NOW + 1, FP_B.board).run();
    expect((await findPc(env as Env, FP_A))?.fp_board).toBe(FP_A.board);
    const two = { ...FP_C, uuid: FP_A.uuid, disk: FP_A.disk };
    expect((await findPc(env as Env, two))?.fp_board).toBe(FP_B.board);
  });

  it("bounds expiry, preserves the template key and returns the blocked release list", async () => {
    const key = await createKey("paid", { validUntil: NOW + 1000, updatesUntil: NOW + 2000, customer: { name: "N".repeat(80) } });
    await admin("/admin/api/releases", { version: "9.9.9", state: "blocked" }, "PUT");
    const first = decodeEnvelope((await (await request("/v1/activate", onlineBody(key.key))).json<any>()).lease);
    expect(first).toMatchObject({ issued: NOW, expires: NOW + 1000, validUntil: NOW + 1000, updatesUntil: NOW + 2000, seats: 1, serverTime: NOW, install: INSTALL_A, kid: "test-2026a", blockedVersions: ["9.9.9"], demo: null });
    expect(first.licensee).toHaveLength(80);
    expect(fromB64(first.templateKey)).toHaveLength(32);
    expect(first.templateKey).toMatch(/^[A-Za-z0-9+/]{43}=$/);
    const next = decodeEnvelope((await (await request("/v1/renew", onlineBody(key.key, { ...FP_A, disk: FP_B.disk }))).json<any>()).lease);
    expect(next.pcId).toBe(first.pcId);
    expect(next.templateKey).toBe(first.templateKey);
    expect(next.fp.disk).toBe(FP_B.disk);
  });
});

describe("seats, moves and offline rights", () => {
  it("moves the least recently seen of multiple seats and records the displaced PC", async () => {
    const key = await createKey("paid", { seats: 2 });
    const a = decodeEnvelope((await (await request("/v1/activate", onlineBody(key.key))).json<any>()).lease);
    const b = decodeEnvelope((await (await request("/v1/activate", onlineBody(key.key, FP_B, INSTALL_B))).json<any>()).lease);
    await request("/v1/renew", onlineBody(key.key), { headers: { "X-Test-Now": String(NOW + 1) } });
    const c = await request("/v1/activate", { ...onlineBody(key.key, FP_C, INSTALL_C), move: true }, { headers: { "X-Test-Now": String(NOW + 2) } });
    expect(c.status).toBe(200);
    expect((await row("SELECT active FROM seats WHERE pc_id=?1", a.pcId)).active).toBe(1);
    expect((await row("SELECT active FROM seats WHERE pc_id=?1", b.pcId)).active).toBe(0);
    expect((await row("SELECT pc_id,at FROM seat_events WHERE event='move'"))).toEqual({ pc_id: b.pcId, at: NOW + 2 });
    expect((await row("SELECT COUNT(*) AS n FROM seats WHERE active=1")).n).toBe(2);
  });
  it("leaves the seat and events unchanged on a deactivation with no moves left", async () => {
    const key = await createKey("paid", { movesPerYear: 0 });
    await request("/v1/activate", onlineBody(key.key));
    const seats = await env.DB.prepare("SELECT * FROM seats").all(), events = await env.DB.prepare("SELECT * FROM seat_events").all(), pc = await row("SELECT * FROM pcs");
    await error(await request("/v1/deactivate", { key: key.key, install: INSTALL_A, fp: FP_A }), 409, "no_moves_left");
    expect((await env.DB.prepare("SELECT * FROM seats").all()).results).toEqual(seats.results);
    expect((await env.DB.prepare("SELECT * FROM seat_events").all()).results).toEqual(events.results);
    expect(await row("SELECT * FROM pcs")).toEqual(pc);
  });

  it("restores moves exactly after 365 days using the test clock", async () => {
    const key = await createKey("paid", { movesPerYear: 1 });
    await request("/v1/activate", onlineBody(key.key));
    await request("/v1/activate", { ...onlineBody(key.key, FP_B, INSTALL_B), move: true });
    await error(await request("/v1/activate", { ...onlineBody(key.key), move: true }, { headers: { "X-Test-Now": String(NOW + 365 * 86400 - 1) } }), 409, "no_moves_left");
    expect((await request("/v1/activate", { ...onlineBody(key.key), move: true }, { headers: { "X-Test-Now": String(NOW + 365 * 86400) } })).status).toBe(200);
    expect((await row("SELECT COUNT(*) AS n FROM seats WHERE active=1")).n).toBe(1);
  });

  it("offline activation consumes a seat, respects allow_offline and expires at the earlier bound", async () => {
    const key = await createKey("paid", { validUntil: NOW + 400 * 86400 });
    const body = { key: key.key, install: INSTALL_A, fp: FP_A, nonce: "nonce_12345678", app: APP };
    const lease = decodeEnvelope((await (await request("/v1/offline/activate", body)).json<any>()).lease);
    expect(lease.expires).toBe(NOW + 365 * 86400);
    expect((await row("SELECT COUNT(*) AS n FROM seats WHERE active=1")).n).toBe(1);
    await error(await request("/v1/activate", onlineBody(key.key, FP_B, INSTALL_B)), 409, "no_seats");
    const short = await createKey("paid", { validUntil: NOW + 100 });
    expect(decodeEnvelope((await (await request("/v1/offline/activate", { ...body, key: short.key })).json<any>()).lease).expires).toBe(NOW + 100);
    const denied = await createKey("paid", { allowOffline: false });
    await error(await request("/v1/offline/activate", { ...body, key: denied.key }), 403, "not_allowed");
    expect(await row("SELECT * FROM seats WHERE key_id=?1", denied.id)).toBeNull();
  });
});

describe("telemetry flood and allow-list defenses", () => {
  it("silently drops unknown installs without telemetry or per-install rate rows", async () => {
    const response = await request("/v1/telemetry", { install: INSTALL_A, reports: [VALID_REPORT] });
    expect(await response.json()).toEqual({ ok: true, accepted: 0 });
    expect((await row("SELECT COUNT(*) AS n FROM telemetry_daily")).n).toBe(0);
    expect((await row("SELECT COUNT(*) AS n FROM rate_limits WHERE route='telemetry-install-day'")).n).toBe(0);
  });

  it("accepts reports from deactivated and previous installs that held a seat", async () => {
    const key = await createKey("paid");
    await request("/v1/activate", onlineBody(key.key));
    await request("/v1/renew", onlineBody(key.key, FP_A, INSTALL_B));
    await request("/v1/deactivate", { key: key.key, install: INSTALL_B, fp: FP_A });
    for (const install of [INSTALL_A, INSTALL_B]) {
      expect(await (await request("/v1/telemetry", { install, reports: [VALID_REPORT] })).json()).toEqual({ ok: true, accepted: 1 });
      expect((await row("SELECT key_id FROM telemetry_daily WHERE install=?1", install)).key_id).toBe(key.id);
    }
  });

  it("limits made-up install floods to 200 daily requests per IP", async () => {
    const hash = await hmacHex(env.KEY_PEPPER, "192.0.2.5");
    await env.DB.prepare("INSERT INTO rate_limits(route,subject_hash,window_start,count,expires_at) VALUES('telemetry-ip-day',?1,?2,199,?3)").bind(hash, Math.floor(NOW / 86400) * 86400, NOW + 86400).run();
    expect(await (await request("/v1/telemetry", { install: INSTALL_A, reports: [VALID_REPORT] })).json()).toEqual({ ok: true, accepted: 0 });
    const response = await request("/v1/telemetry", { install: INSTALL_B, reports: [VALID_REPORT] });
    expect((await error(response, 429, "rate_limited")).retryAfter).toBe(Math.floor(NOW / 86400) * 86400 + 86400 - NOW);
    expect((await row("SELECT COUNT(*) AS n FROM telemetry_daily")).n).toBe(0);
  });

  it.each(["constructor", "__proto__", "toString", "hasOwnProperty"])("rejects prototype-name extra field %s at every object level", async name => {
    const key = await createKey("paid");
    await request("/v1/activate", onlineBody(key.key));
    for (const location of ["root", "computer", "templates", "screen", "fault"]) {
      const report: any = structuredClone(VALID_REPORT);
      const target = location === "root" ? report : location === "computer" ? report.computer : location === "templates" ? report.use.templates : location === "screen" ? report.computer.screens[0] : report.health.errors[0];
      Object.defineProperty(target, name, { value: "C:\\private\\student", enumerable: true });
      expect(validateTelemetry(report)).not.toBeNull();
      await error(await request("/v1/telemetry", { install: INSTALL_A, reports: [report] }), 400, "bad_request");
    }
    expect((await row("SELECT COUNT(*) AS n FROM telemetry_daily")).n).toBe(0);
  });

  it("rejects an invalid report atomically and upserts valid daily reports", async () => {
    const key = await createKey("paid");
    await request("/v1/activate", onlineBody(key.key));
    const response = await request("/v1/telemetry", { install: INSTALL_A, reports: [VALID_REPORT, { ...VALID_REPORT, day: "2027-02-30" }] });
    expect((await error(response, 400, "bad_request")).field).toBe("reports[1].day");
    expect((await row("SELECT COUNT(*) AS n FROM telemetry_daily")).n).toBe(0);
    for (const sheetsRead of [100, 200]) expect(await (await request("/v1/telemetry", { install: INSTALL_A, reports: [{ ...VALID_REPORT, use: { ...VALID_REPORT.use, sheetsRead } }] })).json()).toEqual({ ok: true, accepted: 1 });
    expect((await row("SELECT COUNT(*) AS n FROM telemetry_daily")).n).toBe(1);
    expect(JSON.parse((await row("SELECT report_json FROM telemetry_daily")).report_json).use.sheetsRead).toBe(200);
  });

  it.each(["2027-01-16", "2026-12-05", "2027-02-30"])("rejects disallowed report day %s", async day => {
    await error(await request("/v1/telemetry", { install: INSTALL_A, reports: [{ ...VALID_REPORT, day }] }), 400, "bad_request");
  });

  it("checks every schema string, number, object and array against the deployed validator", () => {
    const root: any = telemetrySchema;
    const walk = (node: any): void => {
      if (node.$ref) node = root.$defs[node.$ref.split("/").pop()];
      if (node.type === "object") {
        expect(node.additionalProperties).toBe(false);
        for (const child of Object.values(node.properties)) walk(child);
      } else if (node.type === "array") {
        expect(validateTelemetry(Array(node.maxItems + 1).fill(null), node)).not.toBeNull();
        walk(node.items);
      } else if (node.type === "string") {
        for (const value of ["C:\\Users\\Student", "/Users/student", "file:secret", "x".repeat((node.maxLength ?? 100) + 1), "\u202e/secret"]) expect(validateTelemetry(value, node)).not.toBeNull();
      } else if (["integer", "number"].includes(node.type)) {
        for (const value of [-1, node.maximum + 1, Infinity, "1", null]) expect(validateTelemetry(value, node)).not.toBeNull();
        if (node.type === "integer") expect(validateTelemetry(0.5, node)).not.toBeNull();
      } else expect(validateTelemetry("true", node)).not.toBeNull();
    };
    walk(root);
    expect(validateTelemetry(VALID_REPORT)).toBeNull();
  });
});

describe("body and input hardening", () => {
  it.each(["/v1/activate", "/v1/renew", "/v1/deactivate", "/v1/demo/ticket", "/v1/demo/seal", "/v1/offline/activate"])("returns key_not_found for a valid but unissued key on %s", async path => {
    const key = (await generateLicenceKey()).display;
    const body = path === "/v1/demo/ticket" ? ticketBody(key, 1)
      : path === "/v1/demo/seal" ? sealBody(key, "t_000000000000")
      : path === "/v1/offline/activate" ? { key, fp: FP_A, install: INSTALL_A, nonce: "nonce_12345678", app: APP }
      : onlineBody(key);
    await error(await request(path, body), 404, "key_not_found");
  });

  it("returns 404 for an unknown POST even without Content-Type and requires JSON on known routes", async () => {
    await error(await SELF.fetch("https://api.test/unknown", { method: "POST", body: "{}" }), 404, "not_found");
    await error(await SELF.fetch("https://api.test/v1/activate", { method: "POST", body: "{}" }), 400, "bad_request");
  });
  it.each([16 * 1024, 64 * 1024])("stops a streamed body above %s bytes without Content-Length before draining it", async limit => {
    let reads = 0, cancelled = false;
    const stream = new ReadableStream<Uint8Array>({ pull(controller) { reads++; controller.enqueue(new Uint8Array(4096)); if (reads === 100) controller.close(); }, cancel() { cancelled = true; } });
    const req = new Request("https://api.test/v1/activate", { method: "POST", body: stream, headers: { "Content-Type": "application/json" } });
    expect(req.headers.has("Content-Length")).toBe(false);
    await expect(readJson(req, limit)).rejects.toMatchObject({ code: "payload_too_large", status: 413 });
    expect(reads).toBeLessThan(25);
    expect(cancelled).toBe(true);
  });

  it.each(["{", "null", "[]", "", "true", "\u0000"])("returns JSON bad_request for malformed or non-object body %j", async body => {
    await error(await SELF.fetch("https://api.test/v1/activate", { method: "POST", headers: { "Content-Type": "application/json" }, body }), 400, "bad_request");
  });

  it.each([
    { install: 7 }, { install: INSTALL_A + "x" }, { fp: "wrong" }, { fp: { ...FP_A, uuid: "A".repeat(32) } },
    { vm: { is: "false", vendor: "" } }, { vm: { is: false, vendor: "x".repeat(41) } },
    { app: { ...APP, version: "1.2.3\u200b" } }, { app: { ...APP, build: "x".repeat(41) } }, { app: { ...APP, platform: "win-x64\u202e" } },
    { os: { name: "windows", version: 11, build: "" } }, { os: { name: "windows", version: "11", build: "x".repeat(41) } }, { move: "true" }
  ])("refuses invalid common input %j", async extra => {
    const key = await createKey("paid");
    await error(await request("/v1/activate", { ...onlineBody(key.key), ...extra }), 400, "bad_request");
    expect((await row("SELECT COUNT(*) AS n FROM seats")).n).toBe(0);
  });

  it("rejects Unicode confusables and SQL-looking values in constrained text fields", async () => {
    const key = await createKey("paid");
    const sql = "'; DROP TABLE keys;--";
    for (const extra of [{ key: sql }, { key: key.key.replace("CRTR", "ＣＲＴＲ") }]) await error(await request("/v1/activate", { ...onlineBody(key.key), ...extra }), 400, "key_format");
    for (const extra of [{ install: sql }, { fp: { ...FP_A, uuid: sql } }, { app: { ...APP, version: sql } }, { app: { ...APP, platform: sql } }, { os: { name: sql, version: "", build: "" } }]) await error(await request("/v1/activate", { ...onlineBody(key.key), ...extra }), 400, "bad_request");
    await request("/v1/activate", onlineBody(key.key));
    for (const extra of [{ runId: sql }, { ticketId: sql }, { digest: sql }]) await error(await request("/v1/demo/seal", { ...sealBody(key.key, "t_000000000000"), ...extra }), 400, "bad_request");
    await error(await request("/v1/offline/activate", { key: key.key, install: INSTALL_A, fp: FP_A, app: APP, nonce: sql }), 400, "bad_request");
    for (const extra of [{ email: sql }, { phone: sql }]) await error(await request("/v1/demo-request", { name: "Teacher", website: "", ...extra }), 400, "bad_request");
    await error(await admin("/admin/api/releases", { version: sql, state: "blocked" }, "PUT"), 400, "bad_request");
    expect((await row("SELECT COUNT(*) AS n FROM keys")).n).toBe(1);
  });

  it("stores SQL-looking permitted text as data and parameterises admin searches", async () => {
    const sql = "'; DROP TABLE keys;--";
    const key = await createKey("paid", { customer: { name: sql, school: sql, email: sql, phone: sql }, notes: sql });
    const body = { ...onlineBody(key.key), vm: { is: false, vendor: sql }, app: { ...APP, build: sql }, os: { name: "windows", version: sql, build: sql } };
    expect((await request("/v1/activate", body)).status).toBe(200);
    const pc = await row("SELECT * FROM pcs");
    expect(pc).toMatchObject({ vm_vendor: sql, last_os_version: sql, last_os_build: sql });
    expect((await request("/v1/demo-request", { name: sql, school: sql, email: "", phone: "", message: sql, website: "" })).status).toBe(200);
    expect((await request("/v1/demo-request", { name: "Bot", website: sql })).status).toBe(200);
    expect((await (await admin(`/admin/api/keys?q=${encodeURIComponent(sql)}`, undefined, "GET")).json<any>()).keys).toHaveLength(1);
    for (const q of ["' OR 1=1 --", "%", "\\", "\u202e' OR 1=1 --"]) expect((await (await admin(`/admin/api/keys?q=${encodeURIComponent(q)}`, undefined, "GET")).json<any>()).keys).toHaveLength(0);
    expect((await row("SELECT COUNT(*) AS n FROM keys")).n).toBe(1);
  });

  it.each(["/v1/activate", "/v1/renew", "/v1/deactivate", "/v1/demo/ticket", "/v1/demo/seal", "/v1/telemetry", "/unknown"])("rejects non-website preflight and unsupported methods on %s", async path => {
    for (const method of ["GET", "OPTIONS", "DELETE"]) {
      const response = await request(path, {}, { method, headers: { Origin: "https://site.test" } });
      await error(response, 404, "not_found");
      expect(response.headers.has("Access-Control-Allow-Origin")).toBe(false);
    }
  });

  it("never logs exception values or echoes licence text through unknown telemetry fields", async () => {
    const key = await createKey("paid");
    const log = vi.spyOn(console, "error").mockImplementation(() => {});
    const failed = { ...(env as Env), DB: { prepare: () => { throw new Error(`SQL failure ${key.key} 192.0.2.5`); } } as unknown as D1Database };
    const response = await worker.fetch!(new Request("https://api.test/v1/activate", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(onlineBody(key.key)) }), failed);
    await error(response, 500, "server_error");
    expect(log).toHaveBeenCalledOnce();
    expect(JSON.stringify(log.mock.calls)).not.toContain(key.key);
    expect(JSON.stringify(log.mock.calls)).not.toContain("192.0.2.5");
    log.mockRestore();
    const report = { ...VALID_REPORT, [key.key]: "anything" };
    const text = await (await request("/v1/telemetry", { install: INSTALL_A, reports: [report] })).text();
    expect(text).not.toContain(key.key);
  });
});

describe("rate limit boundaries and privacy", () => {
  it("cleans the exact rate expiry boundary while retaining the exact ticket and telemetry age boundaries", async () => {
    const key = await activateDemo();
    const cutoff = new Date((NOW - 400 * 86400) * 1000).toISOString().slice(0, 10);
    await env.DB.batch([
      env.DB.prepare("INSERT INTO rate_limits(route,subject_hash,window_start,count,expires_at) VALUES('boundary',?1,0,1,?2)").bind("a".repeat(64), NOW),
      env.DB.prepare("UPDATE tickets SET created_at=?1 WHERE id=?2").bind(NOW - 37 * 86400, key.ticketId),
      env.DB.prepare("INSERT INTO telemetry_daily(install,day,report_json,received_at) VALUES(?1,?2,'{}',?3)").bind(INSTALL_A, cutoff, NOW)
    ]);
    await cleanup(env as Env, NOW);
    expect(await row("SELECT * FROM rate_limits WHERE route='boundary'")).toBeNull();
    expect(await row("SELECT * FROM tickets WHERE id=?1", key.ticketId)).not.toBeNull();
    expect(await row("SELECT * FROM telemetry_daily WHERE day=?1", cutoff)).not.toBeNull();
  });
  it.each([
    ["/v1/activate", "activate-ip-hour", 20, 3600, "ip"], ["/v1/activate", "activate-key-day", 50, 86400, "text"],
    ["/v1/renew", "renew-install-day", 30, 86400, "install"], ["/v1/demo/ticket", "ticket-key-hour", 600, 3600, "id"],
    ["/v1/demo/seal", "seal-key-hour", 1200, 3600, "id"], ["/v1/telemetry", "telemetry-install-day", 20, 86400, "install"],
    ["/v1/offline/activate", "offline-ip-day", 20, 86400, "ip"], ["/v1/demo-request", "demo-request-ip-day", 5, 86400, "ip"]
  ] as const)("wires %s to %s with limit %s/%ss", async (path, route, limit, seconds, subjectType) => {
    const key = path.includes("demo/t") || path.includes("demo/s") ? await activateDemo() : await createKey("paid");
    if (!("ticketId" in key)) await request("/v1/activate", onlineBody(key.key));
    const subject = subjectType === "ip" ? "192.0.2.5" : subjectType === "install" ? INSTALL_A : subjectType === "text" ? await normalizeLicenceKey(key.key) : key.id;
    const hash = await hmacHex(env.KEY_PEPPER, subject);
    await env.DB.prepare(`INSERT INTO rate_limits(route,subject_hash,window_start,count,expires_at) VALUES(?1,?2,?3,?4,?5)
      ON CONFLICT(route,subject_hash,window_start) DO UPDATE SET count=excluded.count`).bind(route, hash, Math.floor(NOW / seconds) * seconds, limit, NOW + 86400).run();
    const body = path === "/v1/demo/ticket" ? ticketBody(key.key, 1)
      : path === "/v1/demo/seal" ? sealBody(key.key, (key as { ticketId: string }).ticketId)
      : path === "/v1/telemetry" ? { install: INSTALL_A, reports: [VALID_REPORT] }
      : path === "/v1/demo-request" ? { name: "Teacher", website: "" }
      : path === "/v1/offline/activate" ? { key: key.key, install: INSTALL_A, fp: FP_A, nonce: "nonce_12345678", app: APP } : onlineBody(key.key);
    const response = await request(path, body);
    expect((await error(response, 429, "rate_limited")).retryAfter).toBe(Math.floor(NOW / seconds) * seconds + seconds - NOW);
  });
  const limits = [
    ["activate-ip-hour", 20, 3600], ["activate-key-day", 50, 86400], ["renew-install-day", 30, 86400],
    ["ticket-key-hour", 600, 3600], ["seal-key-hour", 1200, 3600], ["telemetry-install-day", 20, 86400],
    ["telemetry-ip-day", 200, 86400], ["offline-ip-day", 20, 86400], ["demo-request-ip-day", 5, 86400],
    ["deactivate-key-day", 10, 86400], ["deactivate-ip-day", 30, 86400]
  ] as const;
  it.each(limits)("enforces %s fixed window %s/%ss and resets at its boundary", async (route, limit, seconds) => {
    const start = Math.floor(NOW / seconds) * seconds;
    const hash = await hmacHex(env.KEY_PEPPER, "subject");
    await env.DB.prepare("INSERT INTO rate_limits(route,subject_hash,window_start,count,expires_at) VALUES(?1,?2,?3,?4,?5)").bind(route, hash, start, limit - 1, NOW + 2 * 86400).run();
    await checkRateLimit(env as Env, route, "subject", limit, seconds, NOW);
    await expect(checkRateLimit(env as Env, route, "subject", limit, seconds, NOW)).rejects.toMatchObject({ code: "rate_limited", status: 429, extra: { retryAfter: start + seconds - NOW } });
    await checkRateLimit(env as Env, route, "subject", limit, seconds, start + seconds);
  });

  it.each([["deactivate-key-day", 10], ["deactivate-ip-day", 30]] as const)("wires the %s limit into deactivate", async (route, limit) => {
    const key = await createKey("paid");
    await request("/v1/activate", onlineBody(key.key));
    const subject = route.includes("key") ? await normalizeLicenceKey(key.key) : "192.0.2.5";
    const hash = await hmacHex(env.KEY_PEPPER, subject);
    await env.DB.prepare("INSERT INTO rate_limits(route,subject_hash,window_start,count,expires_at) VALUES(?1,?2,?3,?4,?5)").bind(route, hash, Math.floor(NOW / 86400) * 86400, limit, NOW + 86400).run();
    await error(await request("/v1/deactivate", { key: key.key, install: INSTALL_A, fp: FP_A }), 429, "rate_limited");
    expect((await row("SELECT active FROM seats")).active).toBe(1);
  });

  it("stores no plain licence key or raw IP in any D1 table after a full flow or in either export format", async () => {
    const paid = await createKey("paid"), demo = await activateDemo();
    await request("/v1/activate", onlineBody(paid.key, FP_B, INSTALL_B));
    await request("/v1/renew", onlineBody(paid.key, FP_B, INSTALL_B));
    await request("/v1/demo/seal", sealBody(demo.key, demo.ticketId));
    await request("/v1/telemetry", { install: INSTALL_A, reports: [VALID_REPORT] });
    await request("/v1/deactivate", { key: paid.key, install: INSTALL_B, fp: FP_B });
    await request("/v1/offline/activate", { key: paid.key, install: INSTALL_B, fp: FP_B, nonce: "nonce_12345678", app: APP });
    await request("/v1/demo-request", { name: "Teacher", school: "School", email: "teacher@example.in", phone: "12345", message: "Pilot", website: "" });
    await admin(`/admin/api/keys/${paid.id}/reveal`);
    const replacement = await (await admin(`/admin/api/keys/${paid.id}/replace`)).json<any>();
    await admin("/admin/api/releases", { version: "9.9.9", state: "blocked" }, "PUT");
    const sensitive = [paid.key, demo.key, replacement.key, await normalizeLicenceKey(paid.key), await normalizeLicenceKey(demo.key), await normalizeLicenceKey(replacement.key), "192.0.2.5"];
    const tables = (await env.DB.prepare("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' AND name NOT LIKE '_cf_%'").all<{ name: string }>()).results;
    for (const { name } of tables) {
      const stored = JSON.stringify((await env.DB.prepare(`SELECT * FROM "${name}"`).all()).results);
      for (const value of sensitive) expect(stored, name).not.toContain(value);
    }
    for (const table of ["keys", "pcs", "seats", "usage", "demo_requests"]) for (const format of ["csv", "json"]) {
      const response = await admin(`/admin/api/export?table=${table}&format=${format}`, undefined, "GET");
      expect(response.status).toBe(200);
      const text = await response.text();
      for (const value of sensitive) expect(text).not.toContain(value);
      expect(text).not.toContain("template_key");
      expect(text).not.toContain("key_enc");
      expect(text).not.toContain("key_hash");
    }
  });

  it("keeps scans spent when cron deletes unsealed tickets and preserves sealed tickets", async () => {
    const key = await activateDemo();
    await env.DB.prepare("UPDATE tickets SET created_at=?1,expires_at=?1 WHERE id=?2").bind(NOW - 38 * 86400, key.ticketId).run();
    const pc = await row("SELECT pc_id FROM tickets WHERE id=?1", key.ticketId);
    await env.DB.prepare("INSERT INTO tickets(id,key_id,pc_id,run_id,granted,created_at,expires_at,sealed,used) VALUES('t_111111111111',?1,?2,?3,1,?4,?4,1,1)")
      .bind(key.id, pc.pc_id, INSTALL_B, NOW - 38 * 86400).run();
    await cleanup(env as Env, NOW);
    expect(await row("SELECT * FROM tickets WHERE id=?1", key.ticketId)).toBeNull();
    expect((await row("SELECT demo_scans_used FROM keys WHERE id=?1", key.id)).demo_scans_used).toBe(60);
    expect(await row("SELECT * FROM tickets WHERE id='t_111111111111'")).not.toBeNull();
  });
});

describe("signing rotation and production", () => {
  it("selects test-2026b strictly by kid and refuses payload, signature and kid forgeries", async () => {
    const rotated = { ...(env as Env), ACTIVE_KID: "test-2026b" };
    for (const t of ["lease", "ticket", "seal"]) {
      const envelope = await signPayload({ aud: "crator", t, v: 1, serverTime: NOW }, rotated);
      const publicKey = async (kid: keyof typeof keys) => crypto.subtle.importKey("raw", Uint8Array.from(fromB64(keys[kid].public_raw_b64)).buffer, "Ed25519", false, ["verify"]);
      const verify = async (kid: keyof typeof keys, payload = envelope.payload, sig = envelope.sig) => crypto.subtle.verify("Ed25519", await publicKey(kid), Uint8Array.from(fromB64(sig)).buffer, Uint8Array.from(fromB64(payload)).buffer);
      expect(envelope.kid).toBe("test-2026b");
      expect(await verify(envelope.kid as keyof typeof keys)).toBe(true);
      expect(await verify("test-2026a")).toBe(false);
      const signature = fromB64(envelope.sig); signature[0] = signature[0]! ^ 1;
      expect(await verify("test-2026b", envelope.payload, b64url(signature))).toBe(false);
      expect(await verify("test-2026b", b64url(new TextEncoder().encode('{"aud":"crator","t":"lease","seats":99999}')))).toBe(false);
    }
  });

  it.each(["/v1/activate", "/v1/renew", "/v1/demo/ticket", "/v1/demo/seal", "/v1/offline/activate"])("refuses test kids on production signing route %s before any D1 mutation", async path => {
    const req = new Request(`https://api.test${path}`, { method: "POST", headers: { "Content-Type": "application/json", "X-Test-Now": "1" }, body: "{}" });
    await error(await worker.fetch!(req, { ...(env as Env), ENVIRONMENT: "production" }), 500, "server_error");
    expect((await row("SELECT COUNT(*) AS n FROM rate_limits")).n).toBe(0);
    expect((await row("SELECT COUNT(*) AS n FROM pcs")).n).toBe(0);
  });

  it("ignores production X-Test-Now in an actual signed lease", async () => {
    const key = await createKey("paid");
    const production = { ...(env as Env), ENVIRONMENT: "production" as const, ACTIVE_KID: "rotation-check", SIGNING_KEYS: JSON.stringify({ "rotation-check": keys["test-2026b"].private_pkcs8_b64 }) };
    const req = new Request("https://api.test/v1/activate", { method: "POST", headers: { "Content-Type": "application/json", "X-Test-Now": "1" }, body: JSON.stringify(onlineBody(key.key)) });
    const before = Math.floor(Date.now() / 1000);
    const response = await worker.fetch!(req, production);
    expect(response.status).toBe(200);
    const payload = decodeEnvelope((await response.json<any>()).lease);
    expect(payload.serverTime).toBeGreaterThanOrEqual(before);
    expect(payload.serverTime).toBeLessThanOrEqual(Math.floor(Date.now() / 1000));
  });

  it("uses 95 random key bits and checks every generated key", async () => {
    const generated = await Promise.all(Array.from({ length: 100 }, generateLicenceKey));
    expect(new Set(generated.map(k => k.normalized)).size).toBe(100);
    for (const key of generated) { expect(key.display).toMatch(/^CRTR-(?:[0-9A-HJKMNP-TV-Z]{5}-){3}[0-9A-HJKMNP-TV-Z]{5}$/); expect(await normalizeLicenceKey(key.display)).toBe(key.normalized); }
  });
});
