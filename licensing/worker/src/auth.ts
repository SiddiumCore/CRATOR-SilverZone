import { fromB64 } from "./crypto";
import { ApiError, readJson } from "./http";
import type { AdminPrincipal, Env } from "./types";

interface AccessJwk extends JsonWebKey { kid?: string }
interface JwkSet { keys: AccessJwk[] }
interface JwtPayload {
  aud?: string | string[];
  exp?: number;
  iss?: string;
  email?: string;
  common_name?: string;
}

const jwksCache = new Map<string, { until: number; value: JwkSet; refreshAfter: number }>();
const jwksPending = new Map<string, Promise<JwkSet>>();

export function clearJwksCache(): void {
  jwksCache.clear();
  jwksPending.clear();
}

async function loadJwks(env: Env, now: number, refresh = false): Promise<JwkSet> {
  const cached = jwksCache.get(env.ACCESS_TEAM_DOMAIN);
  const pending = jwksPending.get(env.ACCESS_TEAM_DOMAIN);
  if (pending) return pending;
  if (cached && ((!refresh && cached.until > now) || cached.refreshAfter > now)) return cached.value;
  // Charge refresh attempts even if the provider fails, and share in-flight fetches.
  if (cached) cached.refreshAfter = now + 60;
  const fetchSet = async (): Promise<JwkSet> => {
    try {
      const url = `https://${env.ACCESS_TEAM_DOMAIN}/cdn-cgi/access/certs`;
      const response = env.JWKS_FETCHER ? await env.JWKS_FETCHER.fetch(url) : await fetch(url);
      if (!response.ok) throw new Error("JWKS unavailable");
      const body = new Request(url, { method: "POST", body: response.body });
      const value = await readJson(body, 64 * 1024) as JwkSet;
      if (!value || !Array.isArray(value.keys) || value.keys.length > 100) throw new Error("Invalid JWKS");
      value.keys = value.keys.filter(item => item !== null && typeof item === "object");
      jwksCache.set(env.ACCESS_TEAM_DOMAIN, { until: now + 3600, value, refreshAfter: cached ? now + 60 : now });
      return value;
    } catch {
      if (!cached) jwksCache.set(env.ACCESS_TEAM_DOMAIN, { until: now + 60, value: { keys: [] }, refreshAfter: now + 60 });
      throw new ApiError("unauthorized", 401);
    }
  };
  const operation = fetchSet();
  jwksPending.set(env.ACCESS_TEAM_DOMAIN, operation);
  try {
    return await operation;
  } finally {
    jwksPending.delete(env.ACCESS_TEAM_DOMAIN);
  }
}

function decodeJson(part: string): Record<string, unknown> {
  try {
    const value: unknown = JSON.parse(new TextDecoder("utf-8", { fatal: true }).decode(fromB64(part)));
    if (!value || typeof value !== "object" || Array.isArray(value)) throw new Error("Invalid JWT object");
    return value as Record<string, unknown>;
  } catch {
    throw new ApiError("unauthorized", 401);
  }
}

export async function authenticateAdmin(request: Request, env: Env, now: number): Promise<AdminPrincipal> {
  const expectedHost = env.ADMIN_HOST.toLowerCase();
  if (new URL(request.url).hostname.toLowerCase() !== expectedHost) throw new ApiError("forbidden", 403);

  if (env.ENVIRONMENT === "test" || env.ENVIRONMENT === "dev") {
    const bypass = request.headers.get("X-Dev-Admin");
    if (bypass && env.ADMIN_EMAILS.split(",").map((value) => value.trim().toLowerCase()).includes(bypass.toLowerCase())) {
      return { actor: bypass.toLowerCase(), readOnly: false };
    }
  }

  const token = request.headers.get("Cf-Access-Jwt-Assertion");
  if (!token || token.length > 16384) throw new ApiError("unauthorized", 401);
  const parts = token.split(".");
  if (parts.length !== 3) throw new ApiError("unauthorized", 401);
  const header = decodeJson(parts[0]!);
  const payload = decodeJson(parts[1]!) as JwtPayload;
  if (header.alg !== "RS256" || typeof header.kid !== "string") throw new ApiError("unauthorized", 401);
  let jwks = await loadJwks(env, now);
  let jwk = jwks.keys.find((item) => item.kid === header.kid && item.kty === "RSA");
  if (!jwk) {
    jwks = await loadJwks(env, now, true);
    jwk = jwks.keys.find((item) => item.kid === header.kid && item.kty === "RSA");
  }
  if (!jwk) throw new ApiError("unauthorized", 401);
  let verified = false;
  try {
    const key = await crypto.subtle.importKey("jwk", jwk, { name: "RSASSA-PKCS1-v1_5", hash: "SHA-256" }, false, ["verify"]);
    verified = await crypto.subtle.verify(
      "RSASSA-PKCS1-v1_5", key, Uint8Array.from(fromB64(parts[2]!)).buffer,
      new TextEncoder().encode(`${parts[0]}.${parts[1]}`)
    );
  } catch {
    throw new ApiError("unauthorized", 401);
  }
  const audience = Array.isArray(payload.aud) ? payload.aud : [payload.aud];
  const expectedIssuer = `https://${env.ACCESS_TEAM_DOMAIN}`;
  if (!verified || !audience.includes(env.ACCESS_AUD) || typeof payload.exp !== "number"
    || payload.exp <= now || payload.iss !== expectedIssuer) {
    throw new ApiError("unauthorized", 401);
  }
  const admins = env.ADMIN_EMAILS.split(",").map((value) => value.trim().toLowerCase()).filter(Boolean);
  if (typeof payload.email === "string" && admins.includes(payload.email.toLowerCase())) {
    return { actor: payload.email.toLowerCase(), readOnly: false };
  }
  const clients = env.EXPORT_CLIENT_IDS.split(",").map((value) => value.trim()).filter(Boolean);
  if (typeof payload.common_name === "string" && clients.includes(payload.common_name)) {
    return { actor: payload.common_name, readOnly: true };
  }
  throw new ApiError("forbidden", 403);
}

export function enforceAdminRoute(principal: AdminPrincipal, request: Request): void {
  if (!principal.readOnly) return;
  const path = new URL(request.url).pathname;
  if (request.method === "GET" && (path === "/admin/api/overview" || path === "/admin/api/export")) return;
  throw new ApiError("forbidden", 403);
}
