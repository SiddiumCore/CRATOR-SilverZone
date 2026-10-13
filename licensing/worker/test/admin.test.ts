import { beforeEach, describe, expect, it } from "vitest";
import { env } from "cloudflare:test";
import {
  FP_A, INSTALL_A, NOW, VALID_REPORT, admin, clearDatabase, createKey, onlineBody, request
} from "./helpers";

beforeEach(clearDatabase);

describe("admin keys", () => {
  it("creates, lists, searches, details and reveals a key with an audit entry", async () => {
    const created = await createKey("paid",
      { customer: { name: "Asha", school: "Central School", email: "asha@example.in", phone: "+91 12345" }, notes: "Pilot" });
    const list = await (await admin("/admin/api/keys?q=Central", undefined, "GET")).json<any>();
    expect(list.keys).toHaveLength(1);
    expect(list.keys[0]).not.toHaveProperty("key_hash");
    expect(list.keys[0]).not.toHaveProperty("key_enc");
    const detail = await admin(`/admin/api/keys/${created.id}`, undefined, "GET");
    expect(detail.status).toBe(200);
    const reveal = await admin(`/admin/api/keys/${created.id}/reveal`);
    expect(await reveal.json()).toEqual({ key: created.key });
    const audit = await env.DB.prepare("SELECT * FROM audit WHERE action='key.reveal'").first<any>();
    expect(audit.actor).toBe("owner@test.invalid");
    expect(audit.changes_json).not.toContain(created.key);
  });

  it("creates the maximum 100 keys in one call", async () => {
    const response = await admin("/admin/api/keys", { type: "paid", count: 100, customer: {}, seats: 1 });
    expect(response.status).toBe(201);
    const body = await response.json<any>();
    expect(body.keys).toHaveLength(100);
    expect(new Set(body.keys.map((key: any) => key.id)).size).toBe(100);
    expect(new Set(body.keys.map((key: any) => key.key)).size).toBe(100);
    expect((await env.DB.prepare("SELECT COUNT(DISTINCT key_hash) AS count FROM keys").first<any>()).count).toBe(100);
    expect((await env.DB.prepare("SELECT COUNT(*) AS count FROM audit WHERE action='key.create'").first<any>()).count).toBe(1);
    expect((await env.DB.prepare("SELECT COUNT(*) AS count FROM keys").first<any>()).count).toBe(100);
  }, 60_000);

  it("supports CSV creation without putting keys into audit", async () => {
    const response = await admin("/admin/api/keys?format=csv", { type: "demo", count: 2, customer: {} });
    expect(response.headers.get("Content-Type")).toContain("text/csv");
    const text = await response.text();
    expect(text).toContain("CRTR-");
    const audit = await env.DB.prepare("SELECT changes_json FROM audit WHERE action='key.create'").first<any>();
    expect(audit.changes_json).not.toContain("CRTR-");
  });

  it("patches and resets moves", async () => {
    const created = await createKey("paid", { movesPerYear: 2 });
    await request("/v1/activate", onlineBody(created.key));
    await request("/v1/deactivate", { key: created.key, install: INSTALL_A, fp: FP_A });
    const response = await admin(`/admin/api/keys/${created.id}`, {
      status: "paused", seats: 3, movesPerYear: 4, resetMoves: true, updatesUntil: NOW + 1000,
      validUntil: null, allowOffline: false, customer: { name: "New", school: "School", email: "", phone: "" }, notes: "Changed"
    }, "PATCH");
    expect(response.status).toBe(200);
    const key = (await response.json<any>()).key;
    expect(key).toMatchObject({ status: "paused", seats: 3, moves_per_year: 4, allow_offline: 0, customer_name: "New" });
    expect((await env.DB.prepare("SELECT COUNT(*) AS count FROM seat_events WHERE event='deactivation'").first<any>()).count).toBe(1);
    expect(key.moves_reset_at).toBe(NOW);
  });

  it("creates, edits, searches, exports and carries over GST and billing details", async () => {
    const refused = await admin("/admin/api/keys", { type: "paid", customer: { gstin: "NOT-A-GSTIN" } });
    expect(refused.status).toBe(400);
    const created = await createKey("paid", { customer: { gstin: "29ABCDE1234F1Z5", billing_name: "TEST First" } });
    expect(await env.DB.prepare("SELECT customer_gstin,customer_billing_name FROM keys WHERE id=?1").bind(created.id).first())
      .toEqual({ customer_gstin: "29ABCDE1234F1Z5", customer_billing_name: "TEST First" });
    const bad = await admin(`/admin/api/keys/${created.id}`, { customer: { gstin: "NOT-A-GSTIN" } }, "PATCH");
    expect(bad.status).toBe(400);
    const billing = { gstin: "07ABCDE1234F1Z5", billing_name: "TEST Trust", billing_address: "1 TEST Road\nNew Delhi" };
    const patched = await admin(`/admin/api/keys/${created.id}`, { customer: billing }, "PATCH");
    expect((await patched.json<any>()).key).toMatchObject({ customer_gstin: billing.gstin,
      customer_billing_name: billing.billing_name, customer_billing_address: billing.billing_address });
    const found = await (await admin("/admin/api/keys?q=1234F1Z5", undefined, "GET")).json<any>();
    expect(found.keys.map((key: any) => key.id)).toEqual([created.id]);
    const exported = await (await admin("/admin/api/export?table=keys", undefined, "GET")).json<any>();
    expect(exported.rows[0]).toMatchObject({ customer_gstin: billing.gstin, customer_billing_name: billing.billing_name });
    const replaced = await (await admin(`/admin/api/keys/${created.id}/replace`, {})).json<any>();
    expect(await env.DB.prepare("SELECT customer_gstin,customer_billing_address FROM keys WHERE id=?1")
      .bind(replaced.id).first()).toEqual({ customer_gstin: billing.gstin, customer_billing_address: billing.billing_address });
  });

  it("converts a demo in place and keeps its PC seat", async () => {
    const created = await createKey("demo");
    await request("/v1/activate", onlineBody(created.key));
    const response = await admin(`/admin/api/keys/${created.id}/convert`, { seats: 5, updatesUntil: NOW + 5000, validUntil: null });
    expect(response.status).toBe(200);
    const row = await env.DB.prepare("SELECT type,seats,allow_offline FROM keys WHERE id=?1").bind(created.id).first<any>();
    expect(row).toEqual({ type: "paid", seats: 5, allow_offline: 1 });
    expect((await env.DB.prepare("SELECT COUNT(*) AS count FROM seats WHERE key_id=?1 AND active=1")
    .bind(created.id)
    .first<any>()).count).toBe(1);
  });

  it("replaces a key, revokes the old one, and moves seats", async () => {
    const created = await createKey("paid");
    await request("/v1/activate", onlineBody(created.key));
    const response = await admin(`/admin/api/keys/${created.id}/replace`);
    const replacement = await response.json<any>();
    expect(replacement.key).toMatch(/^CRTR-/);
    expect((await env.DB.prepare("SELECT status FROM keys WHERE id=?1").bind(created.id).first<any>()).status).toBe("revoked");
    expect((await env.DB.prepare("SELECT key_id FROM seats LIMIT 1").first<any>()).key_id).toBe(replacement.id);
  });
});

describe("admin PCs, demos and reporting", () => {
  it("gets a PC, allows another demo, and deactivates without consuming a move", async () => {
    const created = await createKey("paid", { movesPerYear: 0 });
    await request("/v1/activate", onlineBody(created.key));
    const pc = await env.DB.prepare("SELECT id FROM pcs LIMIT 1").first<{ id: string }>();
    const detail = await (await admin(`/admin/api/pcs/${pc!.id}`, undefined, "GET")).json<any>();
    expect(detail.pc).not.toHaveProperty("template_key");
    expect((await admin(`/admin/api/pcs/${pc!.id}/allow-demo`)).status).toBe(200);
    expect((await admin(`/admin/api/keys/${created.id}/seats/${pc!.id}/deactivate`)).status).toBe(200);
    expect((await env.DB.prepare("SELECT event FROM seat_events ORDER BY id DESC LIMIT 1").first<any>()).event).toBe("admin_deactivation");
  });

  it("returns overview, aggregates usage, manages releases and pages audit", async () => {
    const key = await createKey("paid");
    await request("/v1/activate", onlineBody(key.key));
    await request("/v1/telemetry", { install: INSTALL_A, reports: [VALID_REPORT] });
    const overview = await (await admin("/admin/api/overview", undefined, "GET")).json<any>();
    expect(overview.activeSeats).toBe(1);
    expect(overview.activations.days7).toBe(1);
    const usage = await (await admin("/admin/api/usage?days=30", undefined, "GET")).json<any>();
    expect(usage.usage[0]).toMatchObject({ sheetsRead: 100, activeInstalls: 1 });
    expect((await admin("/admin/api/releases", { version: "9.9.9", state: "blocked" }, "PUT")).status).toBe(200);
    const releases = await (await admin("/admin/api/releases", undefined, "GET")).json<any>();
    expect(releases.releases).toMatchObject([{ version: "9.9.9", state: "blocked" }]);
    const audit = await (await admin("/admin/api/audit?limit=2&offset=0", undefined, "GET")).json<any>();
    expect(audit.audit.length).toBeLessThanOrEqual(2);
  });

  it("exports JSON/CSV without plain keys or PC template keys", async () => {
    const created = await createKey("paid");
    await request("/v1/activate", onlineBody(created.key));
    const keysCsv = await (await admin("/admin/api/export?table=keys&format=csv", undefined, "GET")).text();
    expect(keysCsv).not.toContain(created.key);
    expect(keysCsv).not.toContain("key_enc");
    expect(keysCsv).not.toContain("key_hash");
    const pcsJson = await (await admin("/admin/api/export?table=pcs&format=json", undefined, "GET")).text();
    expect(pcsJson).not.toContain("template_key");
    for (const table of ["seats", "usage"]) {
      expect((await admin(`/admin/api/export?table=${table}&format=json`, undefined, "GET")).status).toBe(200);
    }
  });
});
