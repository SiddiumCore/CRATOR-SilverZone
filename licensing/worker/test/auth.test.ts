import { beforeAll, beforeEach, describe, expect, it } from "vitest";
import { env } from "cloudflare:test";
import worker from "../src/index";
import { b64url } from "../src/crypto";
import { clearJwksCache } from "../src/auth";
import type { Env } from "../src/types";
import { NOW, clearDatabase } from "./helpers";

let privateKey: CryptoKey;
let jwk: JsonWebKey & { kid: string };
let publicBytes: ArrayBuffer;

beforeAll(async () => {
  const pair = await crypto.subtle.generateKey(
    { name: "RSASSA-PKCS1-v1_5", modulusLength: 2048, publicExponent: new Uint8Array([1, 0, 1]), hash: "SHA-256" },
    true,
    ["sign", "verify"]
  ) as CryptoKeyPair;
  privateKey = pair.privateKey;
  publicBytes = await crypto.subtle.exportKey("spki", pair.publicKey);
  jwk = { ...(await crypto.subtle.exportKey("jwk", pair.publicKey)), kid: "local-rsa-test", alg: "RS256", use: "sig" };
});

beforeEach(async () => {
  clearJwksCache();
  await clearDatabase();
});

async function jwt(claims: Record<string, unknown>, headerValue: unknown = { alg: "RS256", kid: jwk.kid, typ: "JWT" }): Promise<string> {
  const header = b64url(new TextEncoder().encode(JSON.stringify(headerValue)));
  const payload = b64url(new TextEncoder().encode(JSON.stringify(claims)));
  const signingInput = `${header}.${payload}`;
  const signature = await crypto.subtle.sign("RSASSA-PKCS1-v1_5", privateKey, new TextEncoder().encode(signingInput));
  return `${signingInput}.${b64url(new Uint8Array(signature))}`;
}

function fakeEnv(): Env {
  return {
    ...(env as Env),
    JWKS_FETCHER: {
      fetch: async () => new Response(JSON.stringify({ keys: [jwk] }), { headers: { "Content-Type": "application/json" } })
    } as unknown as Fetcher
  };
}

async function call(path: string, token?: string,
  options: { host?: string; method?: string; environment?: "production" | "test" } = {}): Promise<Response> {
  const headers: Record<string, string> = { "Content-Type": "application/json", "X-Test-Now": String(NOW) };
  if (token) headers["Cf-Access-Jwt-Assertion"] = token;
  const method = options.method ?? "GET";
  const request = new Request(`https://${options.host ?? "admin.test"}${path}`, {
    method, headers, body: method === "GET" ? undefined : JSON.stringify({ type: "paid", count: 1, customer: {} })
  });
  const workerEnv = { ...fakeEnv(), ENVIRONMENT: options.environment ?? "test" } as Env;
  return worker.fetch!(request, workerEnv);
}

const baseClaims = () => ({ iss: "https://access.test", aud: ["test-audience"], exp: NOW + 3600 });

describe("Cloudflare Access authentication", () => {
  it("rejects a missing token", async () => {
    const response = await call("/admin/api/overview");
    expect(response.status).toBe(401);
    expect((await response.json<any>()).error).toBe("unauthorized");
  });

  it("rejects the wrong host, audience, expiry and admin email", async () => {
    const valid = await jwt({ ...baseClaims(), email: "owner@test.invalid" });
    expect((await call("/admin/api/overview", valid, { host: "api.test" })).status).toBe(403);
    expect((await call("/admin/api/overview",
      await jwt({ ...baseClaims(), aud: ["wrong"], email: "owner@test.invalid" }))).status).toBe(401);
    expect((await call("/admin/api/overview", await jwt({ ...baseClaims(), exp: NOW, email: "owner@test.invalid" }))).status).toBe(401);
    expect((await call("/admin/api/overview", await jwt({ ...baseClaims(), email: "other@test.invalid" }))).status).toBe(403);
  });

  it("accepts a local RS256 admin token through the injected fake JWKS service", async () => {
    const token = await jwt({ ...baseClaims(), email: "owner@test.invalid" });
    expect((await call("/admin/api/overview", token)).status).toBe(200);
  });

  it("allows a service token only on overview and export", async () => {
    const token = await jwt({ ...baseClaims(), common_name: "export-client" });
    expect((await call("/admin/api/overview", token)).status).toBe(200);
    expect((await call("/admin/api/export?table=keys&format=json", token)).status).toBe(200);
    expect((await call("/admin/api/keys", token, { method: "POST" })).status).toBe(403);
    expect((await call("/admin/api/keys", token)).status).toBe(403);
    expect((await call("/", token)).status).toBe(403);
    expect((await call("/app.js", token)).status).toBe(403);
    expect((await call("/admin/api/settings", token)).status).toBe(403);
  });

  it("serves panel files only after a valid Access owner JWT", async () => {
    const token = await jwt({ ...baseClaims(), email: "owner@test.invalid" });
    const response = await call("/", token);
    expect(response.status).toBe(200);
    expect(await response.text()).toContain("Licence desk");
    const bad = await call("/app.js", await jwt({ ...baseClaims(), aud: ["wrong"], email: "owner@test.invalid" }));
    expect(bad.status).toBe(401);
    expect(await bad.text()).not.toContain("import");
  });

  it("does not honour the development bypass in production", async () => {
    const request = new Request("https://admin.test/admin/api/overview", { headers: { "X-Dev-Admin": "owner@test.invalid" } });
    const response = await worker.fetch!(request, { ...fakeEnv(), ENVIRONMENT: "production" });
    expect(response.status).toBe(401);
  });
});

const ADMIN_ROUTES = [
  ["GET", "/admin/api/orders"], ["GET", "/admin/api/orders/export.csv"],
  ["GET", "/admin/api/orders/CRT00000000000000000000"],
  ["POST", "/admin/api/orders/CRT00000000000000000000/reconcile"],
  ["POST", "/admin/api/orders/CRT00000000000000000000/email"],
  ["GET", "/admin/api/overview"], ["GET", "/admin/api/keys"], ["POST", "/admin/api/keys"],
  ["GET", "/admin/api/keys/k_000000000000"], ["POST", "/admin/api/keys/k_000000000000/reveal"],
  ["PATCH", "/admin/api/keys/k_000000000000"], ["POST", "/admin/api/keys/k_000000000000/convert"],
  ["POST", "/admin/api/keys/k_000000000000/replace"], ["POST", "/admin/api/keys/k_000000000000/seats/p_000000000000/deactivate"],
  ["GET", "/admin/api/pcs/p_000000000000"], ["POST", "/admin/api/pcs/p_000000000000/allow-demo"],
  ["GET", "/admin/api/usage"],
  ["GET", "/admin/api/releases"], ["PUT", "/admin/api/releases"], ["GET", "/admin/api/audit"],
  ["GET", "/admin/api/export?table=keys&format=json"]
] as const;

describe.each(ADMIN_ROUTES)("admin route protection: %s %s", (method, path) => {
  it.each(["missing", "expired", "wrong aud", "wrong iss", "none", "HS256", "non-admin",
    "wrong host"])("rejects %s before any database mutation",
    async attack => {
    const claims = { ...baseClaims(), email: "owner@test.invalid" };
    let token: string | undefined;
    if (attack === "expired") token = await jwt({ ...claims, exp: NOW - 1 });
    else if (attack === "wrong aud") token = await jwt({ ...claims, aud: "evil-audience" });
    else if (attack === "wrong iss") token = await jwt({ ...claims, iss: "https://evil.test" });
    else if (attack === "non-admin") token = await jwt({ ...claims, email: "cracker@test.invalid" });
    else if (attack === "none") token = `${b64url(new TextEncoder().encode(JSON.stringify({ alg: "none", kid: jwk.kid })))}.${b64url(new TextEncoder().encode(JSON.stringify(claims)))}.`;
    else if (attack === "HS256") {
      const hmac = await crypto.subtle.importKey("raw", publicBytes, { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
      const input = `${b64url(new TextEncoder().encode(JSON.stringify({ alg: "HS256", kid: jwk.kid })))}.${b64url(new TextEncoder().encode(JSON.stringify(claims)))}`;
      token = `${input}.${b64url(new Uint8Array(await crypto.subtle.sign("HMAC", hmac, new TextEncoder().encode(input))))}`;
    } else if (attack !== "missing") token = await jwt(claims);
    const response = await call(path, token, { method, host: attack === "wrong host" ? "api.test" : "admin.test" });
    const status = attack === "wrong host" || attack === "non-admin" ? 403 : 401;
    expect(response.status).toBe(status);
    expect(await response.json()).toMatchObject({ error: status === 401 ? "unauthorized" : "forbidden", message: expect.any(String) });
    expect((await env.DB.prepare("SELECT COUNT(*) AS n FROM audit").first<any>()).n).toBe(0);
    expect((await env.DB.prepare("SELECT COUNT(*) AS n FROM keys").first<any>()).n).toBe(0);
  });

  it("limits read-only service principals to the two allowed GET routes", async () => {
    const token = await jwt({ ...baseClaims(), common_name: "export-client" });
    const allowed = method === "GET" && (path === "/admin/api/overview" || path.startsWith("/admin/api/export?"));
    expect((await call(path, token, { method })).status).toBe(allowed ? 200 : 403);
    expect((await env.DB.prepare("SELECT COUNT(*) AS n FROM audit").first<any>()).n).toBe(0);
  });
});

describe("JWKS rotation and malformed auth inputs", () => {
  async function cachedCall(workerEnv: Env, token: string, now = NOW): Promise<Response> {
    return worker.fetch!(new Request("https://admin.test/admin/api/overview",
      { headers: { "Cf-Access-Jwt-Assertion": token, "X-Test-Now": String(now) } }),
      workerEnv);
  }

  it("refreshes once on an uncached kid and never more than once per minute", async () => {
    let fetches = 0;
    const workerEnv = { ...(env as Env),
      JWKS_FETCHER: { fetch: async () => { fetches++; return new Response(JSON.stringify({ keys: fetches === 1
        ? [jwk] : [jwk, { ...jwk, kid: "rotated-test" }] })); } } as unknown as Fetcher };
    const valid = await jwt({ ...baseClaims(), email: "owner@test.invalid" });
    const rotated = await jwt({ ...baseClaims(), email: "owner@test.invalid" }, { alg: "RS256", kid: "rotated-test" });
    expect((await cachedCall(workerEnv, valid)).status).toBe(200);
    expect((await cachedCall(workerEnv, rotated)).status).toBe(200);
    expect(fetches).toBe(2);
    const unknown = await jwt({ ...baseClaims(), email: "owner@test.invalid" }, { alg: "RS256", kid: "made-up" });
    for (const now of [NOW, NOW + 59]) expect((await cachedCall(workerEnv, unknown, now)).status).toBe(401);
    expect(fetches).toBe(2);
    expect((await cachedCall(workerEnv, unknown, NOW + 60)).status).toBe(401);
    expect(fetches).toBe(3);
    expect((await cachedCall(workerEnv, valid, NOW + 61)).status).toBe(200);
    expect(fetches).toBe(3);
  });

  it("coalesces simultaneous unknown-kid refreshes and throttles failed refreshes", async () => {
    let fetches = 0;
    const workerEnv = { ...(env as Env),
      JWKS_FETCHER: { fetch: async () => { fetches++; if (fetches > 1) return new Response("unavailable",
        { status: 503 }); return new Response(JSON.stringify({ keys: [jwk] })); } } as unknown as Fetcher };
    const valid = await jwt({ ...baseClaims(), email: "owner@test.invalid" });
    const unknown = await jwt({ ...baseClaims(), email: "owner@test.invalid" }, { alg: "RS256", kid: "made-up" });
    expect((await cachedCall(workerEnv, valid)).status).toBe(200);
    const responses = await Promise.all(Array.from({ length: 12 }, () => cachedCall(workerEnv, unknown)));
    expect(responses.every(r => r.status === 401)).toBe(true);
    expect(fetches).toBe(2);
    expect((await cachedCall(workerEnv, unknown, NOW + 59)).status).toBe(401);
    expect(fetches).toBe(2);
    expect((await cachedCall(workerEnv, unknown, NOW + 60)).status).toBe(401);
    expect(fetches).toBe(3);
  });

  it("throttles cold JWKS failures and failures at the normal cache expiry", async () => {
    let fetches = 0, failing = true;
    const workerEnv = { ...(env as Env), JWKS_FETCHER: { fetch: async () => {
      fetches++;
      return failing ? new Response("unavailable", { status: 503 }) : new Response(JSON.stringify({ keys: [jwk] }));
    } } as unknown as Fetcher };
    const valid = await jwt({ ...baseClaims(), exp: NOW + 10000, email: "owner@test.invalid" });
    for (let i = 0; i < 5; i++) expect((await cachedCall(workerEnv, valid)).status).toBe(401);
    expect(fetches).toBe(1);
    failing = false;
    expect((await cachedCall(workerEnv, valid, NOW + 60)).status).toBe(200);
    expect(fetches).toBe(2);
    failing = true;
    expect((await cachedCall(workerEnv, valid, NOW + 3660)).status).toBe(401);
    for (let i = 0; i < 5; i++) await cachedCall(workerEnv, valid, NOW + 3661);
    expect(fetches).toBe(3);
  });

  it.each([null, [], true, "RS256", { alg: "RS256", kid: 1 }])("rejects malformed JWT header %j with 401", async header => {
    const token = await jwt({ ...baseClaims(), email: "owner@test.invalid" }, header);
    expect((await call("/admin/api/overview", token)).status).toBe(401);
  });

  it.each(["null", "[]", "true", '"owner"'])("rejects malformed JWT claims %s with 401", async raw => {
    const input = `${b64url(new TextEncoder().encode(JSON.stringify({ alg: "RS256", kid: jwk.kid })))}.${b64url(new TextEncoder().encode(raw))}`;
    const token = `${input}.${b64url(new Uint8Array(await crypto.subtle.sign("RSASSA-PKCS1-v1_5", privateKey, new TextEncoder().encode(input))))}`;
    expect((await call("/admin/api/overview", token)).status).toBe(401);
  });

  it("rejects an altered RSA signature and malformed JWKS JSON", async () => {
    const token = await jwt({ ...baseClaims(), email: "owner@test.invalid" });
    const parts = token.split(".");
    parts[2] = b64url(new Uint8Array(256));
    expect((await call("/admin/api/overview", parts.join("."))).status).toBe(401);
    clearJwksCache();
    const workerEnv = { ...(env as Env), JWKS_FETCHER: { fetch: async () => new Response("{") } as unknown as Fetcher };
    expect((await cachedCall(workerEnv, token)).status).toBe(401);
  });
});

describe("bounded Access certificate responses", () => {
  it.each([JSON.stringify({ keys: Array.from({ length: 101 }, () => ({})) }), " ".repeat(65537)])(
    "rejects a certificate response above the key/body cap", async body => {
      const token = await jwt({ ...baseClaims(), email: "owner@test.invalid" });
      const workerEnv = {
        ...fakeEnv(), JWKS_FETCHER: { fetch: async () => new Response(body) } as unknown as Fetcher
      };
      const response = await worker.fetch!(new Request("https://admin.test/admin/api/overview", {
        headers: { "Cf-Access-Jwt-Assertion": token, "X-Test-Now": String(NOW) }
      }), workerEnv);
      expect(response.status).toBe(401);
    }
  );
});
