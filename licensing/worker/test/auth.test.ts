import { beforeAll, beforeEach, describe, expect, it } from "vitest";
import { env } from "cloudflare:test";
import worker from "../src/index";
import { b64url } from "../src/crypto";
import { clearJwksCache } from "../src/auth";
import type { Env } from "../src/types";
import { NOW, clearDatabase } from "./helpers";

let privateKey: CryptoKey;
let jwk: JsonWebKey & { kid: string };

beforeAll(async () => {
  const pair = await crypto.subtle.generateKey(
    { name: "RSASSA-PKCS1-v1_5", modulusLength: 2048, publicExponent: new Uint8Array([1, 0, 1]), hash: "SHA-256" },
    true,
    ["sign", "verify"]
  ) as CryptoKeyPair;
  privateKey = pair.privateKey;
  jwk = { ...(await crypto.subtle.exportKey("jwk", pair.publicKey)), kid: "local-rsa-test", alg: "RS256", use: "sig" };
});

beforeEach(async () => {
  clearJwksCache();
  await clearDatabase();
});

async function jwt(claims: Record<string, unknown>): Promise<string> {
  const header = b64url(new TextEncoder().encode(JSON.stringify({ alg: "RS256", kid: jwk.kid, typ: "JWT" })));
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

async function call(path: string, token?: string, options: { host?: string; method?: string; environment?: "production" | "test" } = {}): Promise<Response> {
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
    expect((await call("/admin/api/overview", await jwt({ ...baseClaims(), aud: ["wrong"], email: "owner@test.invalid" }))).status).toBe(401);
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
  });

  it("does not honour the development bypass in production", async () => {
    const request = new Request("https://admin.test/admin/api/overview", { headers: { "X-Dev-Admin": "owner@test.invalid" } });
    const response = await worker.fetch!(request, { ...fakeEnv(), ENVIRONMENT: "production" });
    expect(response.status).toBe(401);
  });
});
