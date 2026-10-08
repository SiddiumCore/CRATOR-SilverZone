import { beforeEach, describe, expect, it } from "vitest";
import { env } from "cloudflare:test";
import config from "../wrangler.toml?raw";
import { FP_A, FP_B, INSTALL_A, INSTALL_B, NOW, RUN_A, admin, clearDatabase, createKey, decodeEnvelope, onlineBody, request } from "./helpers";

beforeEach(clearDatabase);

describe("admin validation, audit and reporting", () => {
  it.each([
    ["POST", "/admin/api/keys/k_000000000000/reveal"], ["POST", "/admin/api/keys/k_000000000000/replace"],
    ["POST", "/admin/api/keys/k_000000000000/seats/p_000000000000/deactivate"], ["POST", "/admin/api/pcs/p_000000000000/allow-demo"],
    ["POST", "/admin/api/demo-requests/d_000000000000/approve"], ["POST", "/admin/api/demo-requests/d_000000000000/decline"]
  ])("applies JSON/body limits even when %s %s has no body fields", async (method, path) => {
    const response = await admin(path, { ignored: "x".repeat(17 * 1024) }, method);
    expect(response.status).toBe(413);
    expect(await response.json()).toMatchObject({ error: "payload_too_large" });
    expect((await env.DB.prepare("SELECT COUNT(*) AS n FROM audit").first<any>()).n).toBe(0);
  });

  it("rolls back an admin write when its audit insert fails", async () => {
    const key = await createKey("paid");
    await env.DB.prepare("CREATE TRIGGER refuse_audit BEFORE INSERT ON audit BEGIN SELECT RAISE(ABORT,'test-only audit failure'); END").run();
    try {
      expect((await admin(`/admin/api/keys/${key.id}`, { status: "revoked" }, "PATCH")).status).toBe(500);
      expect((await env.DB.prepare("SELECT status FROM keys WHERE id=?1").bind(key.id).first<any>()).status).toBe("active");
    } finally { await env.DB.prepare("DROP TRIGGER refuse_audit").run(); }
  });
  it("sets the top-level Wrangler environment to production with the specified defaults and cron", () => {
    const top = config.split("[env.test.vars]")[0]!;
    expect(top).toMatch(/ENVIRONMENT\s*=\s*"production"/);
    expect(top).toContain('crons = ["17 2 * * *"]');
    for (const [name, value] of Object.entries({ LEASE_DAYS: 30, OFFLINE_DAYS: 365, DEMO_SCANS: 10000, DEMO_VM_SCANS: 1000, DEMO_DAYS: 7, DEMO_MAX_TICKET: 100000, DEFAULT_MOVES: 2 })) expect(top).toContain(`${name} = "${value}"`);
    expect(top).toContain('binding = "DB"');
    expect(top).not.toContain("SIGNING_KEYS");
  });

  it.each(["limit=1.5", "limit=Infinity", "limit=1001", "limit=0", "offset=-1", "offset=NaN", "offset=1.5", "offset=999999999999999999999", "type=evil", "status=evil"])("rejects malformed key-list query %s as bad_request", async query => {
    const response = await admin(`/admin/api/keys?${query}`, undefined, "GET");
    expect(response.status).toBe(400);
    expect(await response.json()).toMatchObject({ error: "bad_request" });
  });

  it.each(["limit=1.5", "offset=Infinity"])("rejects malformed audit query %s as bad_request", async query => {
    expect((await admin(`/admin/api/audit?${query}`, undefined, "GET")).status).toBe(400);
  });

  it.each(["NaN", "Infinity", "-1", "0", "1.5", "401"])("rejects malformed usage days=%s", async days => {
    expect((await admin(`/admin/api/usage?days=${days}`, undefined, "GET")).status).toBe(400);
  });

  it("rejects oversized search text without silently truncating it", async () => {
    expect((await admin(`/admin/api/keys?q=${"a".repeat(201)}`, undefined, "GET")).status).toBe(400);
  });

  it.each([{ seats: "2" }, { movesPerYear: false }, { allowOffline: "false" }])("validates overridden demo creation options %j", async extra => {
    const response = await admin("/admin/api/keys", { type: "demo", ...extra });
    expect(response.status).toBe(400);
    expect((await env.DB.prepare("SELECT COUNT(*) AS n FROM keys").first<any>()).n).toBe(0);
    expect((await env.DB.prepare("SELECT COUNT(*) AS n FROM audit").first<any>()).n).toBe(0);
  });

  it.each([{ seats: "2" }, { movesPerYear: false }, { allowOffline: "false" }, { resetMoves: "true" }])("validates demo patch options %j", async extra => {
    const key = await createKey("demo");
    expect((await admin(`/admin/api/keys/${key.id}`, extra, "PATCH")).status).toBe(400);
    expect((await env.DB.prepare("SELECT COUNT(*) AS n FROM audit WHERE action='key.patch'").first<any>()).n).toBe(0);
  });

  it("approves a request with the permitted 120-character school without a database error", async () => {
    const school = "S".repeat(120);
    expect((await request("/v1/demo-request", { name: "Teacher", school, website: "" })).status).toBe(200);
    const item = await env.DB.prepare("SELECT * FROM demo_requests").first<any>();
    const response = await admin(`/admin/api/demo-requests/${item.id}/approve`);
    expect(response.status).toBe(201);
    const made = await response.json<any>();
    const activation = await request("/v1/activate", onlineBody(made.key));
    expect(decodeEnvelope((await activation.json<any>()).lease).licensee).toBe(school.slice(0, 80));
    expect((await env.DB.prepare("SELECT school FROM demo_requests").first<any>()).school).toBe(school);
  });

  it("creates exactly one key when two approvals race", async () => {
    await request("/v1/demo-request", { name: "Teacher", website: "" });
    const item = await env.DB.prepare("SELECT id FROM demo_requests").first<any>();
    const responses = await Promise.all([admin(`/admin/api/demo-requests/${item.id}/approve`), admin(`/admin/api/demo-requests/${item.id}/approve`)]);
    expect(responses.map(r => r.status).sort()).toEqual([201, 409]);
    expect((await env.DB.prepare("SELECT COUNT(*) AS n FROM keys").first<any>()).n).toBe(1);
    expect((await env.DB.prepare("SELECT COUNT(*) AS n FROM audit WHERE action='demo-request.approve'").first<any>()).n).toBe(1);
  });

  it("approving and declining the same request concurrently makes only one decision", async () => {
    await request("/v1/demo-request", { name: "Teacher", website: "" });
    const item = await env.DB.prepare("SELECT id FROM demo_requests").first<any>();
    const responses = await Promise.all([admin(`/admin/api/demo-requests/${item.id}/approve`), admin(`/admin/api/demo-requests/${item.id}/decline`)]);
    expect(responses.filter(r => r.status === 201 || r.status === 200)).toHaveLength(1);
    expect(responses.filter(r => r.status === 409)).toHaveLength(1);
    const stored = await env.DB.prepare("SELECT status,approved_key_id FROM demo_requests").first<any>();
    const count = (await env.DB.prepare("SELECT COUNT(*) AS n FROM keys").first<any>()).n;
    expect(count).toBe(stored.status === "approved" ? 1 : 0);
    expect((await env.DB.prepare("SELECT COUNT(*) AS n FROM audit WHERE action LIKE 'demo-request.%'").first<any>()).n).toBe(1);
  });

  it("neutralises spreadsheet formulas in CSV while preserving JSON values", async () => {
    const customer = { name: '=HYPERLINK("https://evil.invalid","open")', school: "+1+1", email: "@SUM(1)", phone: "-1+1" };
    await createKey("paid", { customer, notes: "\t=1+1" });
    const csv = await (await admin("/admin/api/export?table=keys&format=csv", undefined, "GET")).text();
    expect(csv).toContain("'=HYPERLINK");
    for (const field of ["'+1+1", "'@SUM(1)", "'-1+1", "'\t=1+1"]) expect(csv).toContain(field);
    const exported = (await (await admin("/admin/api/export?table=keys&format=json", undefined, "GET")).json<any>()).rows[0];
    expect(exported.customer_name).toBe(customer.name);
    expect(exported.notes).toBe("\t=1+1");
  });

  it("counts UTC today separately from the rolling day and excludes ended demos", async () => {
    const key = await createKey("demo", { demoScans: 100 });
    await request("/v1/activate", onlineBody(key.key));
    const ticket = (count: number, runId: string) => request("/v1/demo/ticket", { key: key.key, install: INSTALL_A, fp: FP_A, runId, count });
    await ticket(60, RUN_A);
    await env.DB.prepare("UPDATE tickets SET created_at=?1").bind(Math.floor(NOW / 86400) * 86400 - 1).run();
    await ticket(10, INSTALL_B);
    const overview = (await (await admin("/admin/api/overview", undefined, "GET")).json<any>());
    expect(overview).toMatchObject({ activeDemos: 1, scans: { today: 10, days7: 70, days30: 70 } });
    await admin(`/admin/api/keys/${key.id}`, { demoScansTotal: 70 }, "PATCH");
    expect((await (await admin("/admin/api/overview", undefined, "GET")).json<any>()).activeDemos).toBe(0);
    await admin(`/admin/api/keys/${key.id}`, { demoScansTotal: 100 }, "PATCH");
    await env.DB.prepare("UPDATE keys SET demo_started_at=?1 WHERE id=?2").bind(NOW - 7 * 86400, key.id).run();
    expect((await (await admin("/admin/api/overview", undefined, "GET")).json<any>()).activeDemos).toBe(0);
  });

  it("audits every write and reveal with actor, target, time and changed fields", async () => {
    const key = await createKey("paid", { seats: 2, customer: { school: "Audit School" }, notes: "Audit note" });
    await request("/v1/activate", onlineBody(key.key));
    const pcId = decodeEnvelope((await (await request("/v1/renew", onlineBody(key.key))).json<any>()).lease).pcId;
    const writes: [string, string, unknown, string, string][] = [
      ["key.reveal", `/admin/api/keys/${key.id}/reveal`, {}, "POST", key.id],
      ["key.patch", `/admin/api/keys/${key.id}`, { status: "paused", notes: "Changed" }, "PATCH", key.id],
      ["pc.allow-demo", `/admin/api/pcs/${pcId}/allow-demo`, {}, "POST", pcId],
      ["seat.deactivate", `/admin/api/keys/${key.id}/seats/${pcId}/deactivate`, {}, "POST", `${key.id}:${pcId}`],
      ["release.put", "/admin/api/releases", { version: "9.9.9", state: "blocked" }, "PUT", "9.9.9"],
      ["key.replace", `/admin/api/keys/${key.id}/replace`, {}, "POST", key.id]
    ];
    for (const [action, path, body, method, target] of writes) {
      expect((await admin(path, body, method)).status).toBe(200);
      const audit = await env.DB.prepare("SELECT * FROM audit WHERE action=?1 ORDER BY id DESC LIMIT 1").bind(action).first<any>();
      expect(audit).toMatchObject({ actor: "owner@test.invalid", target_id: target, at: NOW });
      expect(Object.keys(JSON.parse(audit.changes_json)).length).toBeGreaterThan(0);
      expect(audit.changes_json).not.toContain(key.key);
    }
    const creation = JSON.parse((await env.DB.prepare("SELECT changes_json FROM audit WHERE action='key.create' ORDER BY id LIMIT 1").first<any>()).changes_json);
    expect(creation).toMatchObject({ seats: 2, customer: { school: "Audit School" }, notes: "Audit note" });
    const demo = await createKey("demo");
    expect((await admin(`/admin/api/keys/${demo.id}/convert`, { seats: 2 })).status).toBe(200);
    expect(await env.DB.prepare("SELECT * FROM audit WHERE action='key.convert' AND target_id=?1").bind(demo.id).first()).not.toBeNull();
  });

  it("keeps key, PC and template identity through conversion and replacement", async () => {
    const demo = await createKey("demo");
    const lease = decodeEnvelope((await (await request("/v1/activate", onlineBody(demo.key))).json<any>()).lease);
    await admin(`/admin/api/keys/${demo.id}/convert`, { seats: 2, updatesUntil: NOW + 500, validUntil: null });
    const converted = decodeEnvelope((await (await request("/v1/renew", onlineBody(demo.key))).json<any>()).lease);
    expect(converted).toMatchObject({ keyId: demo.id, pcId: lease.pcId, templateKey: lease.templateKey, type: "paid", demo: null, seats: 2 });
    await request("/v1/activate", onlineBody(demo.key, FP_B, INSTALL_B));
    const replacement = await (await admin(`/admin/api/keys/${demo.id}/replace`)).json<any>();
    const next = decodeEnvelope((await (await request("/v1/renew", onlineBody(replacement.key))).json<any>()).lease);
    expect(next).toMatchObject({ keyId: replacement.id, pcId: lease.pcId, templateKey: lease.templateKey, type: "paid", updatesUntil: NOW + 500, seats: 2 });
    expect((await env.DB.prepare("SELECT COUNT(*) AS n FROM seats WHERE key_id=?1 AND active=1").bind(replacement.id).first<any>()).n).toBe(2);
    expect((await request("/v1/activate", onlineBody(demo.key))).status).toBe(403);
  });
});
