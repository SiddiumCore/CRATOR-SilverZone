import { beforeEach, describe, expect, it } from "vitest";
import { env } from "cloudflare:test";
import { ERROR_MESSAGES } from "../src/http";
import { verifyLease } from "../src/crypto";
import worker from "../src/index";
import type { Env } from "../src/types";
// @ts-expect-error The owner panel uses plain JavaScript modules.
import { confirmations } from "../admin-ui/messages.js";
import { APP, FP_A, FP_B, INSTALL_A, INSTALL_B, NOW, admin, clearDatabase, createKey, decodeEnvelope, onlineBody, request } from "./helpers";

const DAY = 86400;
const FAR = NOW + 36500 * DAY;
beforeEach(clearDatabase);

describe("lifetime paid grants", () => {
  it.each([null, NOW + 2 * DAY, FAR + DAY])("uses the owner's end or 100 years for paid activation and renewal (%s)", async validUntil => {
    const key = await createKey("paid", { validUntil });
    for (const route of ["activate", "renew"]) {
      const response = await request(`/v1/${route}`, onlineBody(key.key));
      expect(response.status).toBe(200);
      expect(decodeEnvelope((await response.json<any>()).lease)).toMatchObject({ expires: validUntil ?? FAR, validUntil });
    }
    expect(FAR).toBeGreaterThan(2 ** 32);
  });

  it.each([null, NOW + 2 * DAY, FAR + DAY])("clips offline files to their owner's end (%s)", async validUntil => {
    const key = await createKey("paid", { validUntil });
    const response = await request("/v1/offline/activate", { key: key.key, install: INSTALL_A, fp: FP_A, app: APP, nonce: "nonce_12345678" });
    expect(response.status).toBe(200);
    expect(decodeEnvelope((await response.json<any>()).lease)).toMatchObject({ offline: true, expires: Math.min(validUntil ?? FAR, FAR), validUntil });
  });

  it("keeps 30-day demo leases and clips shorter demos", async () => {
    const key = await createKey("demo", { demoDays: 60 });
    for (const route of ["activate", "renew"]) {
      expect(decodeEnvelope((await (await request(`/v1/${route}`, onlineBody(key.key))).json<any>()).lease).expires).toBe(NOW + 30 * DAY);
    }
    const short = await createKey("demo", { demoDays: 7, allowRepeatDemo: true });
    expect(decodeEnvelope((await (await request("/v1/activate", onlineBody(short.key, FP_B, INSTALL_B))).json<any>()).lease).expires).toBe(NOW + 7 * DAY);
  });

  it("renews after years offline, receives updates, then signed revoke", async () => {
    const key = await createKey("paid");
    const original = (await (await request("/v1/activate", onlineBody(key.key))).json<any>()).lease;
    const later = NOW + 10 * 365 * DAY;
    await admin(`/admin/api/keys/${key.id}`, { updatesUntil: later + 365 * DAY }, "PATCH");
    let response = await request("/v1/renew", onlineBody(key.key), { headers: { "X-Test-Now": String(later) } });
    expect(decodeEnvelope((await response.json<any>()).lease)).toMatchObject({ status: "active", expires: later + 36500 * DAY, updatesUntil: later + 365 * DAY });
    await admin(`/admin/api/keys/${key.id}`, { status: "revoked" }, "PATCH");
    expect(decodeEnvelope(original).status).toBe("active");
    response = await request("/v1/renew", onlineBody(key.key), { headers: { "X-Test-Now": String(later + 1) } });
    expect(decodeEnvelope((await response.json<any>()).lease).status).toBe("revoked");
  });

  it.each([false, true])("delivers signed cancellation after an admin reset (offline=%s)", async offline => {
    const key = await createKey("paid");
    const body = onlineBody(key.key);
    const response = offline
      ? await request("/v1/offline/activate", { key: key.key, install: INSTALL_A, fp: FP_A, app: APP, nonce: "nonce_12345678" })
      : await request("/v1/activate", body);
    const lease = (await response.json<any>()).lease;
    const pcId = decodeEnvelope(lease).pcId;
    expect((await admin(`/admin/api/keys/${key.id}/seats/${pcId}/deactivate`)).status).toBe(200);
    const credential = offline ? { ...body, key: undefined, lease } : body;
    const renewed = await request("/v1/renew", credential);
    expect(renewed.status).toBe(200);
    expect(decodeEnvelope((await renewed.json<any>()).lease)).toMatchObject({ status: "revoked", seatsUsed: 0, offline });
    expect((await request("/v1/activate", onlineBody(key.key, FP_B, INSTALL_B))).status).toBe(200);
  });

  it("authenticates optional offline renewal and release without a saved key", async () => {
    const key = await createKey("paid");
    const lease = (await (await request("/v1/offline/activate", { key: key.key, install: INSTALL_A, fp: FP_A, app: APP, nonce: "nonce_12345678" })).json<any>()).lease;
    const body = { ...onlineBody(key.key), key: undefined, lease };
    const renewed = await request("/v1/renew", body);
    expect(renewed.status).toBe(200);
    expect(decodeEnvelope((await renewed.json<any>()).lease)).toMatchObject({ status: "active", offline: true, expires: FAR });
    expect((await request("/v1/renew", { ...body, fp: FP_B })).status).toBe(409);
    expect((await request("/v1/renew", { ...body, lease: { ...lease, sig: "A".repeat(86) } })).status).toBe(400);
    expect((await request("/v1/renew", { ...body, lease: { ...lease, kid: "unknown" } })).status).toBe(400);
    expect((await request("/v1/deactivate", { install: INSTALL_A, fp: FP_A, lease })).status).toBe(200);
    expect((await env.DB.prepare("SELECT COUNT(*) AS n FROM seat_events WHERE event='deactivation'").first<any>()).n).toBe(1);
  });

  it("provides release guidance and the offline warning in admin confirmations", () => {
    expect(ERROR_MESSAGES.release_first).toBe("This licence is active on another PC. On that PC, open Settings → Licence → Move this licence to another PC, then activate here. If that PC no longer works, contact us.");
    for (const action of ["pause", "revoke", "deactivate"] as const) {
      expect(confirmations[action]).toContain("A PC that stays offline keeps working until it next connects.");
    }
  });
});

describe("public-key verification of offline credentials", () => {
  async function offlineLease() {
    const key = await createKey("paid");
    const response = await request("/v1/offline/activate", {
      key: key.key, install: INSTALL_A, fp: FP_A, app: APP, nonce: "nonce_12345678"
    });
    expect(response.status).toBe(200);
    return (await response.json<any>()).lease;
  }

  it.each(["renew", "deactivate"])("accepts an old offline file for %s after deleting its retired private key", async route => {
    const lease = await offlineLease();
    const signing = JSON.parse(env.SIGNING_KEYS);
    const rotated: Env = { ...env, ACTIVE_KID: "test-2026b", SIGNING_KEYS: JSON.stringify({ "test-2026b": signing["test-2026b"] }) };
    expect(lease.kid).toBe("test-2026a");
    expect(JSON.parse(rotated.SIGNING_KEYS)).not.toHaveProperty(lease.kid);
    const body = route === "renew"
      ? { ...onlineBody("unused"), key: undefined, lease }
      : { install: INSTALL_A, fp: FP_A, lease };
    const response = await worker.fetch!(new Request(`https://api.test/v1/${route}`, {
      method: "POST", headers: { "Content-Type": "application/json", "X-Test-Now": String(NOW) }, body: JSON.stringify(body)
    }), rotated);
    expect(response.status).toBe(200);
    if (route === "renew") {
      const renewed = (await response.json<any>()).lease;
      expect(renewed.kid).toBe("test-2026b");
      expect(await verifyLease(renewed, rotated)).toMatchObject({ status: "active", offline: true, expires: FAR });
    } else {
      expect((await env.DB.prepare("SELECT COUNT(*) AS n FROM seats WHERE active=1").first<any>()).n).toBe(0);
    }
  });

  it("verifies using public keys even without any private signing material", async () => {
    const lease = await offlineLease();
    expect(await verifyLease(lease, { ...env, SIGNING_KEYS: "" })).toMatchObject({ type: "paid", offline: true });
  });

  it("refuses TEST credentials in production even after warming the verification cache", async () => {
    const lease = await offlineLease();
    await verifyLease(lease, env);
    await expect(verifyLease(lease, { ...env, ENVIRONMENT: "production" })).rejects.toMatchObject({ code: "bad_request" });
  });

  it("fails closed on missing, malformed, private or mismatched verification keys without using signing keys", async () => {
    const lease = await offlineLease();
    await verifyLease(lease, env);
    const publicKeys = JSON.parse(env.LEASE_VERIFY_KEYS);
    const signing = JSON.parse(env.SIGNING_KEYS);
    for (const keys of ["", "{", "null", "[]", "{}",
      JSON.stringify({ "test-2026a": 32 }),
      JSON.stringify({ "test-2026a": btoa("A".repeat(31)) }),
      JSON.stringify({ "test-2026a": signing["test-2026a"] }),
      JSON.stringify({ "test-2026a": publicKeys["test-2026b"] })]) {
      await expect(verifyLease(lease, { ...env, LEASE_VERIFY_KEYS: keys })).rejects.toMatchObject({ code: "bad_request" });
    }
  });
});
