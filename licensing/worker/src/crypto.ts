import { ApiError } from "./http";
import type { Env } from "./types";

export const CROCKFORD = "0123456789ABCDEFGHJKMNPQRSTVWXYZ";
const encoder = new TextEncoder();
const signingCache = new Map<string, CryptoKey>();
const hmacCache = new Map<string, Promise<CryptoKey>>();
const aesCache = new Map<string, Promise<CryptoKey>>();

function buffer(bytes: Uint8Array): ArrayBuffer {
  return Uint8Array.from(bytes).buffer;
}

export function b64url(bytes: Uint8Array): string {
  let binary = "";
  for (let offset = 0; offset < bytes.length; offset += 8192) {
    binary += String.fromCharCode(...bytes.subarray(offset, offset + 8192));
  }
  return btoa(binary).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

export function fromB64(value: string): Uint8Array {
  const standard = value.replace(/-/g, "+").replace(/_/g, "/");
  const padded = standard + "=".repeat((4 - (standard.length % 4)) % 4);
  const binary = atob(padded);
  return Uint8Array.from(binary, (char) => char.charCodeAt(0));
}

export function randomId(prefix: "k_" | "p_" | "t_" | "d_"): string {
  const bytes = crypto.getRandomValues(new Uint8Array(12));
  let value = prefix;
  for (let index = 0; index < 12; index += 1) value += CROCKFORD[bytes[index]! & 31];
  return value;
}

export function randomTemplateKey(): string {
  return btoa(String.fromCharCode(...crypto.getRandomValues(new Uint8Array(32))));
}

export async function sha256(bytes: Uint8Array | string): Promise<Uint8Array> {
  const input = typeof bytes === "string" ? encoder.encode(bytes) : bytes;
  return new Uint8Array(await crypto.subtle.digest("SHA-256", buffer(input)));
}

export function hex(bytes: Uint8Array): string {
  return Array.from(bytes, (value) => value.toString(16).padStart(2, "0")).join("");
}

export function displayKey(normalized: string): string {
  return `CRTR-${normalized.slice(0, 5)}-${normalized.slice(5, 10)}-${normalized.slice(10, 15)}-${normalized.slice(15, 20)}`;
}

export async function generateLicenceKey(): Promise<{ normalized: string; display: string }> {
  const random = crypto.getRandomValues(new Uint8Array(19));
  let body = "";
  for (const byte of random) body += CROCKFORD[byte & 31];
  const digest = await sha256(body);
  const normalized = body + CROCKFORD[digest[0]! & 31];
  return { normalized, display: displayKey(normalized) };
}

export async function normalizeLicenceKey(raw: unknown): Promise<string> {
  if (typeof raw !== "string") throw new ApiError("key_format", 400);
  let value = raw.toUpperCase().replace(/[\s-]+/g, "");
  if (value.startsWith("CRTR")) value = value.slice(4);
  value = value.replace(/O/g, "0").replace(/[IL]/g, "1");
  if (value.length !== 20 || [...value].some((char) => !CROCKFORD.includes(char))) throw new ApiError("key_format", 400);
  const digest = await sha256(value.slice(0, 19));
  if (value[19] !== CROCKFORD[digest[0]! & 31]) throw new ApiError("key_format", 400);
  return value;
}

async function hmacKey(secret: string): Promise<CryptoKey> {
  let key = hmacCache.get(secret);
  if (!key) {
    key = crypto.subtle.importKey("raw", encoder.encode(secret), { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
    hmacCache.set(secret, key);
    void key.catch(() => hmacCache.delete(secret));
  }
  return key;
}

export async function hmacHex(secret: string, value: string): Promise<string> {
  const signature = await crypto.subtle.sign("HMAC", await hmacKey(secret), encoder.encode(value));
  return hex(new Uint8Array(signature));
}

async function aesKey(encoded: string): Promise<CryptoKey> {
  let key = aesCache.get(encoded);
  if (!key) {
    const raw = fromB64(encoded);
    if (raw.byteLength !== 32) throw new Error("KEY_ENC_KEY must be a base64-encoded 32-byte key");
    key = crypto.subtle.importKey("raw", buffer(raw), "AES-GCM", false, ["encrypt", "decrypt"]);
    aesCache.set(encoded, key);
    void key.catch(() => aesCache.delete(encoded));
  }
  return key;
}

export async function encryptKey(normalized: string, env: Env): Promise<string> {
  const iv = crypto.getRandomValues(new Uint8Array(12));
  const ciphertext = new Uint8Array(await crypto.subtle.encrypt({ name: "AES-GCM", iv: buffer(iv) }, await aesKey(env.KEY_ENC_KEY), encoder.encode(normalized)));
  return `${b64url(iv)}.${b64url(ciphertext)}`;
}

export async function decryptKey(value: string, env: Env): Promise<string> {
  const [ivText, cipherText] = value.split(".");
  if (!ivText || !cipherText) throw new Error("Invalid encrypted key");
  const plaintext = await crypto.subtle.decrypt({ name: "AES-GCM", iv: buffer(fromB64(ivText)) }, await aesKey(env.KEY_ENC_KEY), buffer(fromB64(cipherText)));
  return new TextDecoder().decode(plaintext);
}

export function stableStringify(value: unknown): string {
  if (value === null || typeof value !== "object") return JSON.stringify(value);
  if (Array.isArray(value)) return `[${value.map(stableStringify).join(",")}]`;
  const record = value as Record<string, unknown>;
  return `{${Object.keys(record).sort().map((key) => `${JSON.stringify(key)}:${stableStringify(record[key])}`).join(",")}}`;
}

async function signingKey(env: Env): Promise<CryptoKey> {
  if (env.ENVIRONMENT === "production" && env.ACTIVE_KID.startsWith("test-")) throw new ApiError("server_error", 500);
  const cacheId = `${env.ACTIVE_KID}\0${env.SIGNING_KEYS}`;
  let key = signingCache.get(cacheId);
  if (!key) {
    let parsed: Record<string, string>;
    try {
      parsed = JSON.parse(env.SIGNING_KEYS) as Record<string, string>;
    } catch {
      throw new ApiError("server_error", 500);
    }
    const encoded = parsed[env.ACTIVE_KID];
    if (!encoded) throw new ApiError("server_error", 500);
    try {
      key = await crypto.subtle.importKey("pkcs8", buffer(fromB64(encoded)), { name: "Ed25519" }, false, ["sign"]);
    } catch {
      throw new ApiError("server_error", 500);
    }
    signingCache.set(cacheId, key);
  }
  return key;
}

export async function ensureSigningAvailable(env: Env): Promise<void> {
  await signingKey(env);
}

export interface SignedEnvelope {
  payload: string;
  sig: string;
  kid: string;
}

// Offline files authenticate optional renewal/release using public keys only.
// Retired private signing keys do not need to remain online.
const verificationCache = new Map<string, CryptoKey>();
export async function verifyLease(value: unknown, env: Env): Promise<Record<string, unknown>> {
  if (!value || typeof value !== "object" || Array.isArray(value)) throw new ApiError("bad_request", 400);
  const envelope = value as SignedEnvelope;
  if (typeof envelope.kid !== "string" || typeof envelope.payload !== "string" || typeof envelope.sig !== "string"
    || !/^[A-Za-z0-9_-]+$/.test(envelope.payload) || !/^[A-Za-z0-9_-]{86}$/.test(envelope.sig)) {
    throw new ApiError("bad_request", 400);
  }
  try {
    if (env.ENVIRONMENT === "production" && envelope.kid.startsWith("test-")) {
      throw new ApiError("bad_request", 400);
    }
    const cacheId = `${envelope.kid}\0${env.LEASE_VERIFY_KEYS}`;
    let key = verificationCache.get(cacheId);
    if (!key) {
      const keys = JSON.parse(env.LEASE_VERIFY_KEYS) as Record<string, unknown>;
      if (!keys || typeof keys !== "object" || Array.isArray(keys) || !Object.hasOwn(keys, envelope.kid)) {
        throw new ApiError("bad_request", 400);
      }
      const encoded = keys[envelope.kid];
      if (typeof encoded !== "string") throw new ApiError("bad_request", 400);
      const raw = fromB64(encoded);
      if (raw.byteLength !== 32) throw new ApiError("bad_request", 400);
      key = await crypto.subtle.importKey("raw", buffer(raw), "Ed25519", false, ["verify"]);
      verificationCache.set(cacheId, key);
    }
    const bytes = fromB64(envelope.payload);
    if (!await crypto.subtle.verify("Ed25519", key, buffer(fromB64(envelope.sig)), buffer(bytes))) {
      throw new ApiError("bad_request", 400);
    }
    const payload = JSON.parse(new TextDecoder("utf-8", { fatal: true }).decode(bytes));
    if (payload.aud !== "crator" || payload.t !== "lease" || payload.v !== 1 || payload.kid !== envelope.kid
      || payload.type !== "paid" || payload.offline !== true || typeof payload.keyId !== "string"
      || typeof payload.pcId !== "string") throw new ApiError("bad_request", 400);
    return payload;
  } catch {
    throw new ApiError("bad_request", 400);
  }
}

export async function signPayload(payload: Record<string, unknown>, env: Env): Promise<SignedEnvelope> {
  const bytes = encoder.encode(stableStringify(payload));
  const signature = new Uint8Array(await crypto.subtle.sign("Ed25519", await signingKey(env), bytes));
  return { payload: b64url(bytes), sig: b64url(signature), kid: env.ACTIVE_KID };
}
