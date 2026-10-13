import { beforeEach, describe, expect, it } from "vitest";
import { env } from "cloudflare:test";
import worker from "../src/index";
import { fromB64 } from "../src/crypto";
import keyFixture from "../../../tests/fixtures/licensing/keys_TEST_licence.json";
import type { Env } from "../src/types";
import { CONTACT, FP_A, FP_B, INSTALL_A, INSTALL_B, NOW, RUN_A, TERMS, admin, clearDatabase,
  createKey, decodeEnvelope, demoBody, onlineBody, request } from "./helpers";

beforeEach(clearDatabase);

async function verifyEnvelope(envelope: { payload: string; sig: string }): Promise<any> {
  const key = await crypto.subtle.importKey("raw", Uint8Array.from(fromB64(keyFixture["test-2026a"].public_raw_b64)).buffer,
    "Ed25519", false, ["verify"]);
  expect(await crypto.subtle.verify("Ed25519", key, Uint8Array.from(fromB64(envelope.sig)).buffer,
    Uint8Array.from(fromB64(envelope.payload)).buffer)).toBe(true);
  return decodeEnvelope(envelope);
}

async function start(body = demoBody(), cap?: number): Promise<Response> {
  if (cap === undefined) return request("/v1/demo/start", body);
  return worker.fetch!(new Request("https://api.test/v1/demo/start", {
    method: "POST", headers: { "Content-Type": "application/json", "X-Test-Now": String(NOW),
      "CF-Connecting-IP": "192.0.2.5" }, body: JSON.stringify(body)
  }), { ...env, DEMO_STARTS_PER_DAY: String(cap) } as Env);
}

async function count(table = "keys") {
  return (await env.DB.prepare(`SELECT COUNT(*) AS n FROM ${table}`).first<{ n: number }>())!.n;
}

describe("self-serve demo", () => {
  it("needs the contact details and keeps the optional GST and billing details", async () => {
    const refused = async (contact: unknown, field: string) => {
      const body: Record<string, unknown> = { ...demoBody(), contact };
      if (contact === undefined) delete body.contact;
      const response = await start(body);
      expect(response.status).toBe(400);
      expect(await response.json()).toMatchObject({ error: "bad_request", field });
    };
    await refused(undefined, "contact");
    await refused({ ...CONTACT, name: "" }, "name");
    await refused({ ...CONTACT, name: "A" }, "contact.name");
    await refused({ ...CONTACT, name: " TEST" }, "contact.name");
    await refused({ ...CONTACT, email: "person@school" }, "contact.email");
    await refused({ ...CONTACT, phone: "12345" }, "contact.phone");
    await refused({ ...CONTACT, phone: "+91 98765 43210 ext" }, "contact.phone");
    await refused({ ...CONTACT, gstin: "07ABCDE1234F1A5" }, "contact.gstin");
    await refused({ ...CONTACT, gstin: "07abcde1234f1z5" }, "contact.gstin");
    await refused({ ...CONTACT, billingName: "TEST\tCo" }, "contact.billingName");
    await refused({ ...CONTACT, school: "extra" }, "contact.additionalProperties");
    expect(await count()).toBe(0);
    const billing = { gstin: "07ABCDE1234F1Z5", billingName: "TEST Trust", billingAddress: "1 TEST Road\nNew Delhi 110001" };
    expect((await start({ ...demoBody(), contact: { ...CONTACT, ...billing } })).status).toBe(200);
    expect(await env.DB.prepare(`SELECT customer_name,customer_gstin,customer_billing_name,customer_billing_address
      FROM keys`).first()).toEqual({ customer_name: "TEST Person", customer_gstin: billing.gstin,
      customer_billing_name: billing.billingName, customer_billing_address: billing.billingAddress });
    // A resumed demo (reinstall) keeps the newest details.
    expect((await start({ ...demoBody(FP_A, INSTALL_B), contact: { ...CONTACT, phone: "011 2345 6789" } })).status).toBe(200);
    expect(await env.DB.prepare("SELECT customer_phone,customer_gstin FROM keys").first())
      .toEqual({ customer_phone: "011 2345 6789", customer_gstin: "" });
  });

  it.each([false, true])("starts a signed demo with the correct VM allowance (%s)", async isVm => {
    const response = await start({ ...demoBody(), vm: { is: isVm, vendor: isVm ? "TEST VM" : "" },
      terms: { ...TERMS, institution: "S".repeat(120) } });
    expect(response.status).toBe(200);
    const result = await response.json<any>();
    expect(result.key).toMatch(/^CRTR-(?:[0-9A-HJKMNP-TV-Z]{5}-){3}[0-9A-HJKMNP-TV-Z]{5}$/);
    expect(await verifyEnvelope(result.lease)).toMatchObject({ type: "demo", offline: false,
      licensee: "S".repeat(80), demo: { scansLeft: isVm ? 1000 : 10000, endsAt: NOW + 7 * 86400 } });
    expect(await env.DB.prepare("SELECT * FROM keys").first()).toMatchObject({ origin: "app", seats: 1,
      moves_per_year: 0, allow_offline: 0, updates_until: null, valid_until: null, customer_name: "TEST Person",
      customer_school: "S".repeat(80), customer_email: "person@school.test", customer_phone: "+91 98765 43210",
      customer_gstin: "", customer_billing_name: "", customer_billing_address: "", notes: "" });
    expect(await env.DB.prepare("SELECT * FROM pcs").first()).toMatchObject({ demo_used: 1, allow_demo_again: 0 });
    expect(await count("acceptances")).toBe(1);
  });

  it("resumes a usable demo after reinstall even at the cap, preserving its start and scans", async () => {
    const first = await (await start(demoBody(), 1)).json<any>();
    const resumed = await start(demoBody(FP_A, INSTALL_B), 1);
    expect(resumed.status).toBe(200);
    const result = await resumed.json<any>();
    expect(result.key).toBe(first.key);
    expect(decodeEnvelope(result.lease)).toMatchObject({ keyId: decodeEnvelope(first.lease).keyId, install: INSTALL_B });
    expect(await count()).toBe(1);
    expect(await env.DB.prepare("SELECT install FROM seats").first()).toEqual({ install: INSTALL_B });
    const stored = await env.DB.prepare("SELECT created_at,demo_started_at FROM keys").first();
    expect(stored).toEqual({ created_at: NOW, demo_started_at: NOW });
  });

  it.each(["days", "scans", "paused", "revoked", "expired", "inactive"])("refuses a used PC when its demo is %s", async state => {
    await start();
    const change = state === "days" ? `demo_started_at=${NOW - 7 * 86400}`
      : state === "scans" ? "demo_scans_used=demo_scans_total"
      : state === "expired" ? `valid_until=${NOW}` : `status='${state}'`;
    if (state === "inactive") await env.DB.prepare("UPDATE seats SET active=0").run();
    else await env.DB.prepare(`UPDATE keys SET ${change}`).run();
    const response = await start();
    expect(response.status).toBe(403);
    expect(await response.json()).toMatchObject({ error: "demo_used_on_pc" });
    expect(await count()).toBe(1);
  });

  it("resumes an active owner-issued demo and refuses another after it ends", async () => {
    const key = await createKey("demo");
    await request("/v1/activate", onlineBody(key.key));
    expect((await (await start()).json<any>()).key).toBe(key.key);
    await env.DB.prepare("UPDATE keys SET demo_scans_used=demo_scans_total").run();
    expect(await (await start()).json()).toMatchObject({ error: "demo_used_on_pc" });
    expect(await count()).toBe(1);
  });

  it.each(["app", "key"])("consumes Allow another demo once through %s", async path => {
    const first = await (await start()).json<any>();
    const pcId = decodeEnvelope(first.lease).pcId;
    await env.DB.prepare("UPDATE keys SET demo_scans_used=demo_scans_total").run();
    await admin(`/admin/api/pcs/${pcId}/allow-demo`);
    if (path === "app") expect((await start()).status).toBe(200);
    else {
      const second = await createKey("demo");
      expect((await request("/v1/activate", onlineBody(second.key))).status).toBe(200);
    }
    expect(await env.DB.prepare("SELECT demo_used,allow_demo_again FROM pcs").first()).toEqual({ demo_used: 1, allow_demo_again: 0 });
    await env.DB.prepare("UPDATE keys SET demo_scans_used=demo_scans_total").run();
    expect(await (await start()).json()).toMatchObject({ error: "demo_used_on_pc" });
    const third = await createKey("demo");
    expect(await (await request("/v1/activate", onlineBody(third.key))).json()).toMatchObject({ error: "demo_used_on_pc" });
  });

  it("preserves an allowance on resume and for repeat-demo keys", async () => {
    const first = await (await start()).json<any>();
    await admin(`/admin/api/pcs/${decodeEnvelope(first.lease).pcId}/allow-demo`);
    expect((await start()).status).toBe(200);
    expect(await env.DB.prepare("SELECT allow_demo_again FROM pcs").first()).toEqual({ allow_demo_again: 1 });
    const repeat = await createKey("demo");
    await env.DB.prepare("UPDATE keys SET allow_repeat_demo=1 WHERE id=?1").bind(repeat.id).run();
    expect((await request("/v1/activate", onlineBody(repeat.key))).status).toBe(200);
    expect(await env.DB.prepare("SELECT allow_demo_again FROM pcs").first()).toEqual({ allow_demo_again: 1 });
  });

  it.each([undefined, null, {}, { ...TERMS, institution: "" }, { ...TERMS, acceptedAt: true },
    { ...TERMS, version: "bad" }, { ...TERMS, extra: "student" }])("requires valid terms (%j)", async terms => {
    const response = await start({ ...demoBody(), terms });
    expect(response.status).toBe(400);
    expect(await response.json()).toMatchObject({ error: "bad_request", ...(terms === undefined ? { field: "terms" } : {}) });
    expect(await count()).toBe(0);
    expect(await count("pcs")).toBe(0);
  });

  it("limits every call, including resumes, to 10 per network per day with only a hashed counter", async () => {
    for (let i = 0; i < 10; i++) expect((await start()).status).toBe(200);
    const response = await start();
    expect(response.status).toBe(429);
    expect(await response.json()).toMatchObject({ error: "rate_limited", retryAfter: expect.any(Number) });
    const row = await env.DB.prepare("SELECT * FROM rate_limits WHERE route='demo-start-ip-day'").first<any>();
    expect(row.subject_hash).toMatch(/^[0-9a-f]{64}$/);
    expect(JSON.stringify(row)).not.toContain("192.0.2.5");
    expect(row.expires_at).toBe(NOW + 2 * 86400);
  });

  it("caps only new app keys in the rolling day, including converted keys", async () => {
    await createKey("demo");
    const first = await (await start(demoBody(), 1)).json<any>();
    expect(await (await start(demoBody(FP_B, INSTALL_B), 1)).json()).toMatchObject({ error: "demo_busy" });
    await admin(`/admin/api/keys/${decodeEnvelope(first.lease).keyId}/convert`, {});
    expect((await start(demoBody(FP_B, INSTALL_B), 1)).status).toBe(503);
    await env.DB.prepare("UPDATE keys SET created_at=?1 WHERE origin='app'").bind(NOW - 86400).run();
    expect((await start(demoBody(FP_B, INSTALL_B), 1)).status).toBe(200);
  });

  it.each([1, 300])("two simultaneous starts on the same PC create exactly one seated key (cap %s)", async cap => {
    const responses = await Promise.all([start(demoBody(), cap), start(demoBody(FP_A, INSTALL_B), cap)]);
    expect(responses.map(response => response.status)).toEqual([200, 200]);
    const results = await Promise.all(responses.map(response => response.json<any>()));
    expect(results[0].key).toBe(results[1].key);
    expect(await count()).toBe(1);
    expect(await count("pcs")).toBe(1);
    expect(await count("seats")).toBe(1);
    expect(await count("seat_events")).toBe(1);
  });

  it("enforces the global cap inside the transaction when different PCs race", async () => {
    const responses = await Promise.all([start(demoBody(), 1), start(demoBody(FP_B, INSTALL_B), 1)]);
    expect(responses.map(response => response.status).sort()).toEqual([200, 503]);
    expect(await count()).toBe(1);
    expect(await count("seats")).toBe(1);
  });

  it("rolls back key insertion and allowance consumption if taking the seat fails", async () => {
    const initial = await (await start()).json<any>();
    await env.DB.prepare("UPDATE keys SET demo_scans_used=demo_scans_total").run();
    await admin(`/admin/api/pcs/${decodeEnvelope(initial.lease).pcId}/allow-demo`);
    await env.DB.prepare("CREATE TRIGGER refuse_demo_seat BEFORE INSERT ON seats BEGIN SELECT RAISE(ABORT,'TEST seat failure'); END").run();
    try {
      expect((await start()).status).toBe(500);
      expect(await count()).toBe(1);
      expect(await env.DB.prepare("SELECT demo_used,allow_demo_again FROM pcs").first()).toEqual({ demo_used: 1, allow_demo_again: 1 });
    } finally { await env.DB.prepare("DROP TRIGGER refuse_demo_seat").run(); }
  });

  it("supports renew, tickets and seals using the returned key", async () => {
    const result = await (await start()).json<any>();
    const ticketResponse = await request("/v1/demo/ticket", { key: result.key, install: INSTALL_A, fp: FP_A, runId: RUN_A, count: 10 });
    const ticket = decodeEnvelope((await ticketResponse.json<any>()).ticket);
    expect(ticket.granted).toBe(10);
    expect((await request("/v1/demo/seal", { key: result.key, install: INSTALL_A, fp: FP_A, runId: RUN_A,
      ticketId: ticket.ticketId, used: 8, digest: "a".repeat(64) })).status).toBe(200);
    const renewal = await request("/v1/renew", onlineBody(result.key));
    expect(decodeEnvelope((await renewal.json<any>()).lease).demo.scansLeft).toBe(9992);
  });

  it("reports rolling 1/7/30-day starts even after demo conversion", async () => {
    const first = await (await start()).json<any>();
    await start(demoBody(FP_B, INSTALL_B));
    const firstId = decodeEnvelope(first.lease).keyId;
    await admin(`/admin/api/keys/${firstId}/convert`, {});
    await env.DB.prepare("UPDATE keys SET created_at=?1 WHERE id=?2").bind(NOW - 8 * 86400, firstId).run();
    let overview = await (await admin("/admin/api/overview", undefined, "GET")).json<any>();
    expect(overview.demosStarted).toEqual({ day: 1, days7: 1, days30: 2 });
    await env.DB.prepare("UPDATE keys SET created_at=?1 WHERE id=?2").bind(NOW - 31 * 86400, firstId).run();
    overview = await (await admin("/admin/api/overview", undefined, "GET")).json<any>();
    expect(overview.demosStarted).toEqual({ day: 1, days7: 1, days30: 1 });
  });

  it("uses the cap's rolling day boundary and counts converted app keys", async () => {
    const first = await (await start()).json<any>();
    const id = decodeEnvelope(first.lease).keyId;
    await admin(`/admin/api/keys/${id}/convert`, {});
    await createKey("demo");
    await env.DB.prepare("UPDATE keys SET created_at=?1 WHERE id=?2").bind(NOW - 86400 + 1, id).run();
    let overview = await (await admin("/admin/api/overview", undefined, "GET")).json<any>();
    expect(overview.demosStarted).toEqual({ day: 1, days7: 1, days30: 1 });
    expect(overview.demoStartsPerDay).toBe(300);
    expect((await start(demoBody(FP_B, INSTALL_B), 1)).status).toBe(503);
    await env.DB.prepare("UPDATE keys SET created_at=?1 WHERE id=?2").bind(NOW - 86400, id).run();
    overview = await (await admin("/admin/api/overview", undefined, "GET")).json<any>();
    expect(overview.demosStarted).toEqual({ day: 0, days7: 1, days30: 1 });
    expect((await start(demoBody(FP_B, INSTALL_B), 1)).status).toBe(200);
  });

  it("reports app origins and counts without offering request routes or exports", async () => {
    await createKey("demo");
    await start();
    expect((await request("/v1/demo-request", {})).status).toBe(404);
    expect((await admin("/admin/api/demo-requests", undefined, "GET")).status).toBe(404);
    expect((await admin("/admin/api/demo-requests/d_000000000000/approve")).status).toBe(404);
    expect((await admin("/admin/api/export?table=demo_requests", undefined, "GET")).status).toBe(400);
    const overview = await (await admin("/admin/api/overview", undefined, "GET")).json<any>();
    expect(overview.demosStarted).toEqual({ day: 1, days7: 1, days30: 1 });
    expect(overview.demoStartsPerDay).toBe(300);
    expect(overview).not.toHaveProperty("demoRequestsNew");
    const list = await (await admin("/admin/api/keys?origin=app", undefined, "GET")).json<any>();
    expect(list.keys).toHaveLength(1);
    expect(list.keys[0].origin).toBe("app");
    const detail = await (await admin(`/admin/api/keys/${list.keys[0].id}`, undefined, "GET")).json<any>();
    expect(detail.key.origin).toBe("app");
    expect((await request("/v1/demo/start", {}, { method: "OPTIONS", headers: { Origin: "https://site.test" } })).status).toBe(404);
    expect((await start()).headers.has("Access-Control-Allow-Origin")).toBe(false);
  });
});
