import { beforeEach, describe, expect, it } from "vitest";
import { env } from "cloudflare:test";
import worker from "../src/index";
import { fromB64 } from "../src/crypto";
import { nowSeconds } from "../src/http";
import { cleanup } from "../src/db";
import type { Env } from "../src/types";
import keyFixture from "../../../tests/fixtures/licensing/keys_TEST_licence.json";
import {
  APP, FP_A, FP_B, INSTALL_A, INSTALL_B, NOW, RUN_A, VALID_REPORT,
  admin, clearDatabase, createKey, decodeEnvelope, onlineBody, request
} from "./helpers";

async function code(response: Response): Promise<string> {
  return (await response.json<{ error: string }>()).error;
}

async function verifyEnvelope(envelope: { payload: string; sig: string; kid: string }): Promise<any> {
  const key = await crypto.subtle.importKey("raw", Uint8Array.from(fromB64(keyFixture["test-2026a"].public_raw_b64)).buffer, "Ed25519", false, ["verify"]);
  const payload = fromB64(envelope.payload);
  expect(await crypto.subtle.verify("Ed25519", key, Uint8Array.from(fromB64(envelope.sig)).buffer, Uint8Array.from(payload).buffer)).toBe(true);
  const changed = Uint8Array.from(payload);
  changed[0] = changed[0]! ^ 1;
  expect(await crypto.subtle.verify("Ed25519", key, Uint8Array.from(fromB64(envelope.sig)).buffer, changed.buffer)).toBe(false);
  return JSON.parse(new TextDecoder().decode(payload));
}

beforeEach(clearDatabase);

describe("activation, PC matching and seats", () => {
  it("activates a paid key and returns a complete signed lease", async () => {
    const key = await createKey("paid", { customer: { school: "Example School" } });
    const response = await request("/v1/activate", onlineBody(key.key));
    expect(response.status).toBe(200);
    expect(response.headers.get("Access-Control-Allow-Origin")).toBeNull();
    const payload = await verifyEnvelope((await response.json<any>()).lease);
    expect(payload).toMatchObject({ aud: "crator", t: "lease", v: 1, type: "paid", licensee: "Example School", status: "active", offline: false, seatsUsed: 1, movesLeft: 2 });
    expect(payload.features).toEqual({ ai: true, evaluateAny: true, exportTemplates: true, watermark: false });
    expect(payload.fp).toEqual(FP_A);
  });

  it("uses 2-of-4 matching and learns a replacement disk", async () => {
    const key = await createKey("paid");
    expect((await request("/v1/activate", onlineBody(key.key))).status).toBe(200);
    const changed = { ...FP_A, disk: "eeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee" };
    expect((await request("/v1/renew", onlineBody(key.key, changed))).status).toBe(200);
    const pcs = await env.DB.prepare("SELECT * FROM pcs").all<any>();
    expect(pcs.results).toHaveLength(1);
    expect(pcs.results[0].fp_disk).toBe(changed.disk);
  });

  it("matches a stored one-part PC only when all its parts match", async () => {
    const key = await createKey("paid", { seats: 2 });
    const onePart = { uuid: FP_A.uuid, disk: "", guid: "", board: "" };
    expect((await request("/v1/activate", onlineBody(key.key, onePart))).status).toBe(200);
    expect((await request("/v1/renew", onlineBody(key.key, { ...onePart, disk: FP_A.disk }))).status).toBe(200);
    expect((await env.DB.prepare("SELECT COUNT(*) AS count FROM pcs").first<any>()).count).toBe(1);
    const other = { uuid: "", disk: FP_B.disk, guid: "", board: "" };
    expect((await request("/v1/activate", onlineBody(key.key, other, INSTALL_B))).status).toBe(200);
    expect((await env.DB.prepare("SELECT COUNT(*) AS count FROM pcs").first<any>()).count).toBe(2);
  });

  it("does not merge cloned lab PCs that share only a guid", async () => {
    const key = await createKey("paid", { seats: 2 });
    const cloneA = { uuid: FP_A.uuid, disk: FP_A.disk, guid: FP_A.guid, board: FP_A.board };
    const cloneB = { uuid: FP_B.uuid, disk: FP_B.disk, guid: FP_A.guid, board: FP_B.board };
    expect((await request("/v1/activate", onlineBody(key.key, cloneA))).status).toBe(200);
    expect((await request("/v1/activate", onlineBody(key.key, cloneB, INSTALL_B))).status).toBe(200);
    expect((await env.DB.prepare("SELECT COUNT(*) AS count FROM pcs").first<any>()).count).toBe(2);
  });

  it("reports full seats, moves the least-recent seat, then refuses another move", async () => {
    const key = await createKey("paid", { seats: 1, movesPerYear: 1 });
    expect((await request("/v1/activate", onlineBody(key.key))).status).toBe(200);
    const full = await request("/v1/activate", onlineBody(key.key, FP_B, INSTALL_B));
    expect(full.status).toBe(409);
    expect(await full.json()).toMatchObject({ error: "no_seats", seats: 1, movesLeft: 1 });
    expect((await request("/v1/activate", { ...onlineBody(key.key, FP_B, INSTALL_B), move: true })).status).toBe(200);
    const refused = await request("/v1/activate", { ...onlineBody(key.key, FP_A, INSTALL_A), move: true });
    expect(refused.status).toBe(409);
    expect(await code(refused)).toBe("no_moves_left");
  });

  it("deactivates paid seats, counts the move, and refuses demos", async () => {
    const paid = await createKey("paid", { movesPerYear: 1 });
    await request("/v1/activate", onlineBody(paid.key));
    const response = await request("/v1/deactivate", { key: paid.key, install: INSTALL_A, fp: FP_A });
    expect(await response.json()).toEqual({ ok: true, movesLeft: 0 });
    const demo = await createKey("demo");
    const refused = await request("/v1/deactivate", { key: demo.key, install: INSTALL_A, fp: FP_A });
    expect(await code(refused)).toBe("not_allowed");
  });
});

describe("key states and renewal", () => {
  it("reports active PCs and counts only paid moves inside the 365-day window", async () => {
    const key = await createKey("paid", { seats: 2, movesPerYear: 2 });
    await request("/v1/activate", onlineBody(key.key));
    const second = decodeEnvelope((await (await request("/v1/activate", onlineBody(key.key, FP_B, INSTALL_B))).json<any>()).lease);
    expect(second).toMatchObject({ seats: 2, seatsUsed: 2, movesLeft: 2 });
    const pc = await env.DB.prepare("SELECT id FROM pcs LIMIT 1").first<{ id: string }>();
    for (const [event, at] of [["move", NOW - 365 * 86400], ["deactivation", NOW - 1], ["admin_deactivation", NOW]] as const) {
      await env.DB.prepare("INSERT INTO seat_events(key_id,pc_id,event,at) VALUES(?1,?2,?3,?4)").bind(key.id, pc!.id, event, at).run();
    }
    const renewed = decodeEnvelope((await (await request("/v1/renew", onlineBody(key.key))).json<any>()).lease);
    expect(renewed).toMatchObject({ seatsUsed: 2, movesLeft: 1 });
    await request("/v1/deactivate", { key: key.key, install: INSTALL_B, fp: FP_B });
    const after = decodeEnvelope((await (await request("/v1/renew", onlineBody(key.key))).json<any>()).lease);
    expect(after).toMatchObject({ seatsUsed: 1, movesLeft: 0 });
  });

  it("reports demo PCs with a null move allowance on activation and renewal", async () => {
    const key = await createKey("demo");
    for (const route of ["activate", "renew"]) {
      const response = await request(`/v1/${route}`, onlineBody(key.key));
      expect(response.status).toBe(200);
      expect(decodeEnvelope((await response.json<any>()).lease)).toMatchObject({ seatsUsed: 1, movesLeft: null });
    }
  });

  it("refuses paused, revoked and expired activation", async () => {
    for (const state of ["paused", "revoked"] as const) {
      const key = await createKey("paid");
      await env.DB.prepare("UPDATE keys SET status=?2 WHERE id=?1").bind(key.id, state).run();
      expect(await code(await request("/v1/activate", onlineBody(key.key)))).toBe(`key_${state}`);
    }
    const expired = await createKey("paid", { validUntil: NOW - 1 });
    expect(await code(await request("/v1/activate", onlineBody(expired.key)))).toBe("key_expired");
  });

  it("renews paused and revoked keys with signed status leases", async () => {
    const key = await createKey("paid");
    await request("/v1/activate", onlineBody(key.key));
    for (const state of ["paused", "revoked"] as const) {
      await env.DB.prepare("UPDATE keys SET status=?2 WHERE id=?1").bind(key.id, state).run();
      const response = await request("/v1/renew", onlineBody(key.key));
      expect(response.status).toBe(200);
      expect((await verifyEnvelope((await response.json<any>()).lease)).status).toBe(state);
    }
  });

  it("requires an activated matching PC for renewal", async () => {
    const key = await createKey("paid");
    expect(await code(await request("/v1/renew", onlineBody(key.key)))).toBe("not_activated");
  });
});

describe("demo tickets and seals", () => {
  it("starts a VM demo with 1,000 scans and rejects a different demo until allowed", async () => {
    const first = await createKey("demo");
    const vmBody = { ...onlineBody(first.key), vm: { is: true, vendor: "VMware" } };
    const lease = decodeEnvelope((await (await request("/v1/activate", vmBody)).json<any>()).lease);
    expect(lease.demo).toMatchObject({ scansTotal: 1000, scansLeft: 1000, vm: true });
    const second = await createKey("demo");
    expect(await code(await request("/v1/activate", { ...vmBody, key: second.key }))).toBe("demo_used_on_pc");
    const pc = await env.DB.prepare("SELECT id FROM pcs LIMIT 1").first<{ id: string }>();
    expect((await admin(`/admin/api/pcs/${pc!.id}/allow-demo`)).status).toBe(200);
    expect((await request("/v1/activate", { ...vmBody, key: second.key })).status).toBe(200);
  });

  it("ends demos by days and by scan balance", async () => {
    const timed = await createKey("demo");
    await request("/v1/activate", onlineBody(timed.key));
    const afterEnd = String(NOW + 7 * 86400);
    const ended = await request("/v1/demo/ticket", { key: timed.key, install: INSTALL_A, fp: FP_A, runId: RUN_A, count: 1 }, { headers: { "X-Test-Now": afterEnd } });
    expect(await code(ended)).toBe("demo_ended");

    const scans = await createKey("demo", { demoScans: 10 });
    await request("/v1/activate", onlineBody(scans.key, FP_B, INSTALL_B));
    expect((await request("/v1/demo/ticket", { key: scans.key, install: INSTALL_B, fp: FP_B, runId: RUN_A, count: 10 })).status).toBe(200);
    const empty = await request("/v1/demo/ticket", { key: scans.key, install: INSTALL_B, fp: FP_B, runId: INSTALL_A, count: 1 });
    expect(await empty.json()).toMatchObject({ error: "no_scans_left", scansLeft: 0 });
  });

  it("allows exactly one of two concurrent tickets that would overspend", async () => {
    const key = await createKey("demo", { demoScans: 100 });
    await request("/v1/activate", onlineBody(key.key));
    const make = (runId: string) => request("/v1/demo/ticket", { key: key.key, install: INSTALL_A, fp: FP_A, runId, count: 60 });
    const responses = await Promise.all([make(RUN_A), make(INSTALL_B)]);
    expect(responses.map((response) => response.status).sort()).toEqual([200, 409]);
    const row = await env.DB.prepare("SELECT demo_scans_used FROM keys WHERE id=?1").bind(key.id).first<any>();
    expect(row.demo_scans_used).toBe(60);
    expect((await env.DB.prepare("SELECT COUNT(*) AS count FROM tickets").first<any>()).count).toBe(1);
  });

  it("refunds a seal once, repeats identical bytes, and rejects changed or other-PC seals", async () => {
    const key = await createKey("demo", { demoScans: 100 });
    await request("/v1/activate", onlineBody(key.key));
    const ticketResponse = await request("/v1/demo/ticket", { key: key.key, install: INSTALL_A, fp: FP_A, runId: RUN_A, count: 100 });
    const ticketEnvelope = (await ticketResponse.json<any>()).ticket;
    const ticketPayload = await verifyEnvelope(ticketEnvelope);
    const body = { key: key.key, install: INSTALL_A, fp: FP_A, ticketId: ticketPayload.ticketId, runId: RUN_A, used: 40, digest: "a".repeat(64) };
    const first = await request("/v1/demo/seal", body);
    const firstText = await first.text();
    await verifyEnvelope(JSON.parse(firstText).seal);
    const repeated = await request("/v1/demo/seal", body);
    expect(await repeated.text()).toBe(firstText);
    expect((await env.DB.prepare("SELECT demo_scans_used FROM keys WHERE id=?1").bind(key.id).first<any>()).demo_scans_used).toBe(40);
    expect(await code(await request("/v1/demo/seal", { ...body, used: 41 }))).toBe("seal_mismatch");

    const paid = await createKey("paid");
    await request("/v1/activate", onlineBody(paid.key, FP_B, INSTALL_B));
    expect(await code(await request("/v1/demo/seal", { ...body, fp: FP_B, install: INSTALL_B }))).toBe("ticket_mismatch");
  });

  it("rejects oversized ticket counts before spending scans", async () => {
    const key = await createKey("demo", { demoScans: 200000 });
    await request("/v1/activate", onlineBody(key.key));
    expect(await code(await request("/v1/demo/ticket", { key: key.key, install: INSTALL_A, fp: FP_A, runId: RUN_A, count: 100001 }))).toBe("count_too_large");
  });
});

describe("telemetry and website routes", () => {
  it("accepts a complete allow-listed report and rejects unsafe variants", async () => {
    const key = await createKey("paid");
    await request("/v1/activate", onlineBody(key.key));
    expect((await request("/v1/telemetry", { install: INSTALL_A, reports: [VALID_REPORT] })).status).toBe(200);
    expect((await env.DB.prepare("SELECT COUNT(*) AS count FROM telemetry_daily").first<any>()).count).toBe(1);
    const variants = [
      { ...VALID_REPORT, extra: 1 },
      { ...VALID_REPORT, computer: { ...VALID_REPORT.computer, cpu: "C:\\Users\\Student" } },
      { ...VALID_REPORT, computer: { ...VALID_REPORT.computer, gpu: "A".repeat(101) } },
      { ...VALID_REPORT, day: "2027-01-16" }
    ];
    for (const report of variants) {
      const response = await request("/v1/telemetry", { install: INSTALL_A, reports: [report] });
      expect(response.status).toBe(400);
      expect(await code(response)).toBe("bad_request");
    }
  });

  it("offline-activates paid keys with CORS and rejects demos and wrong origins", async () => {
    const paid = await createKey("paid");
    const body = { key: paid.key, install: INSTALL_A, fp: FP_A, nonce: "nonce_12345678", app: APP };
    const response = await request("/v1/offline/activate", body, { headers: { Origin: "https://site.test" } });
    expect(response.headers.get("Access-Control-Allow-Origin")).toBe("https://site.test");
    expect((await verifyEnvelope((await response.json<any>()).lease)).offline).toBe(true);
    const demo = await createKey("demo");
    expect(await code(await request("/v1/offline/activate", { ...body, key: demo.key }, { headers: { Origin: "https://site.test" } }))).toBe("not_allowed");
    const wrong = await request("/v1/offline/activate", body, { headers: { Origin: "https://evil.test" } });
    expect(wrong.status).toBe(403);
    expect(wrong.headers.get("Access-Control-Allow-Origin")).toBeNull();
  });

  it("answers website preflight only for the configured origin", async () => {
    const ok = await request("/v1/demo-request", {}, { method: "OPTIONS", headers: { Origin: "https://site.test" } });
    expect(ok.status).toBe(200);
    expect(ok.headers.get("Access-Control-Allow-Methods")).toContain("OPTIONS");
    expect((await request("/v1/demo-request", {}, { method: "OPTIONS", headers: { Origin: "https://bad.test" } })).status).toBe(403);
  });

  it("honours the demo-request honeypot and stores a genuine request", async () => {
    const bait = { name: "Bot", school: "", email: "", phone: "", students: 1, message: "", website: "spam" };
    expect((await request("/v1/demo-request", bait, { headers: { Origin: "https://site.test" } })).status).toBe(200);
    expect((await env.DB.prepare("SELECT COUNT(*) AS count FROM demo_requests").first<any>()).count).toBe(0);
    const real = { ...bait, name: "Teacher", email: "teacher@example.in", website: "" };
    expect((await request("/v1/demo-request", real, { headers: { Origin: "https://site.test" } })).status).toBe(200);
    expect((await env.DB.prepare("SELECT COUNT(*) AS count FROM demo_requests").first<any>()).count).toBe(1);
  });

  it("rate-limits with retryAfter and stores only an HMAC of the IP", async () => {
    const body = { name: "Teacher", school: "", email: "", phone: "", students: 1, message: "", website: "" };
    for (let index = 0; index < 5; index += 1) expect((await request("/v1/demo-request", body)).status).toBe(200);
    const limited = await request("/v1/demo-request", body);
    expect(limited.status).toBe(429);
    const error = await limited.json<any>();
    expect(error.error).toBe("rate_limited");
    expect(error.retryAfter).toBeGreaterThan(0);
    const stored = await env.DB.prepare("SELECT subject_hash FROM rate_limits LIMIT 1").first<any>();
    expect(stored.subject_hash).toMatch(/^[0-9a-f]{64}$/);
    expect(stored.subject_hash).not.toContain("192.0.2.5");
  });
});

describe("protocol safeguards", () => {
  it("uses JSON 404s and rejects bodies over the limit", async () => {
    const missing = await request("/v1/missing", {});
    expect(missing.status).toBe(404);
    expect(missing.headers.get("Content-Type")).toContain("application/json");
    const large = await request("/v1/activate", { padding: "x".repeat(17 * 1024) });
    expect(large.status).toBe(413);
    expect(await code(large)).toBe("payload_too_large");
  });

  it("cleans expired rate limits, stale telemetry and old unsealed tickets", async () => {
    const key = await createKey("demo");
    await request("/v1/activate", onlineBody(key.key));
    const pc = await env.DB.prepare("SELECT id FROM pcs LIMIT 1").first<{ id: string }>();
    await env.DB.batch([
      env.DB.prepare("INSERT INTO rate_limits(route,subject_hash,window_start,count,expires_at) VALUES('old',?1,0,1,?2)").bind("a".repeat(64), NOW - 1),
      env.DB.prepare("INSERT INTO rate_limits(route,subject_hash,window_start,count,expires_at) VALUES('new',?1,0,1,?2)").bind("b".repeat(64), NOW + 1),
      env.DB.prepare("INSERT INTO telemetry_daily(install,day,report_json,received_at) VALUES(?1,'2025-01-01','{}',?2)").bind(INSTALL_A, NOW),
      env.DB.prepare("INSERT INTO tickets(id,key_id,pc_id,run_id,granted,created_at,expires_at) VALUES('t_000000000000',?1,?2,?3,1,?4,?4)")
        .bind(key.id, pc!.id, RUN_A, NOW - 38 * 86400)
    ]);
    await cleanup(env as Env, NOW);
    expect((await env.DB.prepare("SELECT COUNT(*) AS count FROM rate_limits WHERE route='old'").first<any>()).count).toBe(0);
    expect((await env.DB.prepare("SELECT COUNT(*) AS count FROM rate_limits WHERE route='new'").first<any>()).count).toBe(1);
    expect((await env.DB.prepare("SELECT COUNT(*) AS count FROM telemetry_daily").first<any>()).count).toBe(0);
    expect((await env.DB.prepare("SELECT COUNT(*) AS count FROM tickets").first<any>()).count).toBe(0);
  });

  it("ignores X-Test-Now in production and refuses to sign with a test kid", async () => {
    const production = { ...(env as Env), ENVIRONMENT: "production" as const };
    const clockRequest = new Request("https://api.test/v1/activate", { headers: { "X-Test-Now": "1" } });
    expect(nowSeconds(clockRequest, production)).toBeGreaterThan(1_700_000_000);
    const key = await createKey("paid");
    const req = new Request("https://api.test/v1/activate", {
      method: "POST", headers: { "Content-Type": "application/json", "X-Test-Now": String(NOW), "CF-Connecting-IP": "192.0.2.99" },
      body: JSON.stringify(onlineBody(key.key))
    });
    const response = await worker.fetch!(req, production);
    expect(response.status).toBe(500);
    expect(await code(response)).toBe("server_error");
    expect((await env.DB.prepare("SELECT COUNT(*) AS count FROM seats").first<any>()).count).toBe(0);
  });
});
