import { env, SELF } from "cloudflare:test";
import { beforeEach, describe, expect, it } from "vitest";
import { movesUsed } from "../src/db";
import { FP_A, FP_B, INSTALL_A, INSTALL_B, NOW, RUN_A, VALID_REPORT, admin, clearDatabase, createKey,
  decodeEnvelope, onlineBody, request } from "./helpers";

beforeEach(clearDatabase);
const detail = async (id: string) => (await admin(`/admin/api/keys/${id}`, undefined, "GET")).json<any>();

describe("sparse customer edits", () => {
  it.each(["name", "school", "email", "phone"])("edits only customer.%s and audits the actual change", async field => {
    const customer = { name: "Asha", school: "School", email: "a@example.in", phone: "12345" };
    const key = await createKey("paid", { customer });
    const result = await (await admin(`/admin/api/keys/${key.id}`, { customer: { [field]: "" }, seats: 1 }, "PATCH")).json<any>();
    for (const [name, value] of Object.entries(customer)) expect(result.key[`customer_${name}`]).toBe(name === field ? "" : value);
    const audit = await env.DB.prepare("SELECT changes_json FROM audit WHERE action='key.patch'").first<any>();
    expect(JSON.parse(audit.changes_json)).toEqual({ [`customer.${field}`]: "" });
  });
  it("keeps an empty customer patch and unchanged values out of the change list", async () => {
    const key = await createKey("paid", { customer: { name: "Asha" } });
    await admin(`/admin/api/keys/${key.id}`, { customer: { name: "Asha" } }, "PATCH");
    await admin(`/admin/api/keys/${key.id}`, { customer: {} }, "PATCH");
    const result = await env.DB.prepare("SELECT changes_json FROM audit WHERE action='key.patch'").all<any>();
    expect(result.results.map(row => row.changes_json)).toEqual(["{}", "{}"]);
    expect((await detail(key.id)).key.customer_name).toBe("Asha");
  });
  it("rejects invalid customer data without editing other fields", async () => {
    const key = await createKey("paid", { customer: { school: "Keep" } });
    expect((await admin(`/admin/api/keys/${key.id}`, { customer: { phone: null }, status: "paused" }, "PATCH")).status).toBe(400);
    expect((await detail(key.id)).key).toMatchObject({ status: "active", customer_school: "Keep" });
  });
});

describe("move cutoff everywhere", () => {
  it.each([null, NOW - 10, NOW - 400 * 86400])("uses the greater cutoff %s in leases, admin counts, seat moves and deactivation",
    async reset => {
    const key = await createKey("paid", { movesPerYear: 2 });
    const activated = decodeEnvelope((await (await request("/v1/activate", onlineBody(key.key))).json<any>()).lease);
    await env.DB.prepare("UPDATE keys SET moves_reset_at=?2 WHERE id=?1").bind(key.id, reset).run();
    const cutoff = Math.max(NOW - 365 * 86400, reset ?? 0);
    for (const [event, at] of [["move", cutoff - 1], ["deactivation", cutoff], ["move", NOW - 1], ["admin_deactivation", NOW]] as const) {
      await env.DB.prepare("INSERT INTO seat_events(key_id,pc_id,event,at) VALUES(?1,?2,?3,?4)").bind(key.id,
        activated.pcId, event, at).run();
    }
    expect(await movesUsed(env, key.id, NOW)).toBe(1);
    expect((await detail(key.id)).movesLeft).toBe(1);
    expect((await detail(key.id)).events).toHaveLength(5);
    const list = await (await admin("/admin/api/keys", undefined, "GET")).json<any>();
    expect(list.keys[0].moves_left).toBe(1);
    const exported = await (await admin("/admin/api/export?table=keys", undefined, "GET")).json<any>();
    expect(exported.rows[0].moves_left).toBe(1);
    const renewed = decodeEnvelope((await (await request("/v1/renew", onlineBody(key.key))).json<any>()).lease);
    expect(renewed.movesLeft).toBe(1);
    expect((await request("/v1/deactivate", { key: key.key, fp: FP_A, install: INSTALL_A })).status).toBe(200);
    const moved = await request("/v1/activate", onlineBody(key.key, FP_B, INSTALL_B));
    expect(moved.status).toBe(200);
    expect(decodeEnvelope((await moved.json<any>()).lease).movesLeft).toBe(0);
    expect((await request("/v1/deactivate", { key:key.key, fp:FP_B, install:INSTALL_B })).status).toBe(409);
    await request(`/admin/api/keys/${key.id}`, { resetMoves: true },
      { host:"admin.test", method:"PATCH", headers:{"X-Dev-Admin":"owner@test.invalid", "X-Test-Now":String(NOW+1)} });
    const deactivated = await request("/v1/deactivate", { key:key.key, fp:FP_B, install:INSTALL_B },
      { headers:{"X-Test-Now":String(NOW+2)} });
    expect(deactivated.status).toBe(200);
    expect(await deactivated.json()).toMatchObject({ movesLeft:1 });
    expect((await detail(key.id)).events).toHaveLength(8);
  });
  it("keeps move history and cutoff unchanged if the reset audit fails", async () => {
    const key=await createKey("paid");
    await request("/v1/activate",onlineBody(key.key));
    await request("/v1/deactivate",{key:key.key,install:INSTALL_A,fp:FP_A});
    await env.DB.prepare(`
      CREATE TRIGGER refuse_reset_audit BEFORE INSERT ON audit BEGIN SELECT RAISE(ABORT,'test'); END
    `).run();
    try { expect((await admin(`/admin/api/keys/${key.id}`,{resetMoves:true},"PATCH")).status).toBe(500); }
    finally { await env.DB.prepare("DROP TRIGGER refuse_reset_audit").run(); }
    expect((await detail(key.id)).key.moves_reset_at).toBeNull();
    expect((await detail(key.id)).events).toHaveLength(2);
  });
});

describe("authenticated panel assets", () => {
  it("shows the authenticated owner in the protected page", async () => {
    const response = await admin("/", undefined, "GET");
    expect(response.status).toBe(200);
    expect(await response.text()).toContain('<span id="owner-name">owner@test.invalid</span>');
  });
  it.each(["/", "/admin/", "/index.html", "/app.js", "/panel.css", "/detail.js"])("protects %s and adds security headers", async path => {
    const anonymous=await SELF.fetch(`https://admin.test${path}`);
    expect(anonymous.status).toBe(401);
    expect(anonymous.headers.get("Content-Type")).toContain("application/json");
    expect(await anonymous.text()).not.toContain("<!doctype");
    for(const response of [anonymous,await admin(path,undefined,"GET")]) {
      expect(response.headers.get("Content-Security-Policy")).toContain("connect-src 'self'");
      expect(response.headers.get("Content-Security-Policy")).toContain("frame-ancestors 'none'");
      expect(response.headers.get("Content-Security-Policy")).not.toContain("unsafe-inline");
      expect(response.headers.get("X-Content-Type-Options")).toBe("nosniff");
      expect(response.headers.get("Referrer-Policy")).toBe("no-referrer");
      expect(response.headers.get("Cache-Control")).toBe("no-store");
    }
    const allowed=await admin(path,undefined,"GET");
    expect(allowed.status).toBe(200);
    const publicResponse=await SELF.fetch(`https://api.test${path}`,{headers:{"X-Dev-Admin":"owner@test.invalid"}});
    expect(publicResponse.status).toBe(404);
    expect(publicResponse.headers.get("Content-Type")).toContain("application/json");
  });
  it("keeps missing assets a protected 404 and accepts authenticated HEAD",async()=>{
    expect((await admin('/missing.js',undefined,'GET')).status).toBe(404);
    const response=await SELF.fetch('https://admin.test/app.js',{method:'HEAD',headers:{'X-Dev-Admin':'owner@test.invalid'}});
    expect(response.status).toBe(200); expect(await response.text()).toBe('');
  });
});

describe("owner dashboard data", () => {
  it("does not count reported demo scans twice after conversion", async () => {
    const key=await createKey('demo');
    await request('/v1/activate',onlineBody(key.key));
    await request('/v1/demo/ticket',{key:key.key,fp:FP_A,install:INSTALL_A,runId:RUN_A,count:7});
    await request('/v1/telemetry',{install:INSTALL_A,reports:[{...VALID_REPORT,use:{...VALID_REPORT.use,sheetsRead:7}}]});
    const scans=async()=>(await (await admin('/admin/api/overview',undefined,'GET')).json<any>()).scans.today;
    expect(await scans()).toBe(7);
    await admin(`/admin/api/keys/${key.id}/convert`,{seats:1});
    expect(await scans()).toBe(7);
    const replaced=await (await admin(`/admin/api/keys/${key.id}/replace`)).json<any>();
    expect((await detail(replaced.id)).audit[0].target_id).toBe(key.id);
  });
  it("counts only active full PCs and includes paid scans and feature totals", async () => {
    const paid=await createKey('paid'); const demo=await createKey('demo');
    await request('/v1/activate',onlineBody(paid.key));
    await request('/v1/activate',onlineBody(demo.key,FP_B,INSTALL_B));
    await request('/v1/telemetry',{install:INSTALL_A,reports:[VALID_REPORT]});
    const overview=await (await admin('/admin/api/overview',undefined,'GET')).json<any>();
    expect(overview).toMatchObject({activePaidPcs:1,activeDemos:1,scans:{today:100}});
    const usage=await (await admin('/admin/api/usage',undefined,'GET')).json<any>();
    expect(usage.usage[0].features).toMatchObject({evaluations:1,readWithAiBoxes:2,'export.xlsx':1});
    expect((await detail(paid.id)).audit[0].action).toBe('key.create');
    await admin(`/admin/api/keys/${paid.id}`,{status:'paused'},'PATCH');
    expect((await (await admin('/admin/api/overview',undefined,'GET')).json<any>()).activePaidPcs).toBe(0);
    const settings=await (await admin('/admin/api/settings',undefined,'GET')).json<any>();
    expect(settings.downloadUrl).toBe('https://site.test/download/');
  });
});
