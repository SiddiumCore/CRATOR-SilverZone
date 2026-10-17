import { env } from "cloudflare:test";
import { afterEach, describe, expect, it, vi } from "vitest";
import { b64url, decryptKey, encryptKey, fromB64, hex, hmacHex } from "../src/crypto";

afterEach(() => vi.restoreAllMocks());

describe("per-isolate secret-key caches", () => {
  it("shares HMAC imports across concurrent/warm calls and rotates by secret value", async () => {
    const first = crypto.randomUUID(); const second = crypto.randomUUID();
    const encoder = new TextEncoder(); const value = "TEST cached message";
    const reference = await crypto.subtle.importKey("raw", encoder.encode(first),
      { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
    const expected = hex(new Uint8Array(await crypto.subtle.sign("HMAC", reference, encoder.encode(value))));
    const imports = vi.spyOn(crypto.subtle, "importKey");
    expect(await Promise.all([hmacHex(first, value), hmacHex(first, value)])).toEqual([expected, expected]);
    expect(await hmacHex(first, value)).toBe(expected); expect(imports).toHaveBeenCalledTimes(1);
    const rotated = await hmacHex(second, value); expect(rotated).not.toBe(expected);
    expect(await hmacHex(second, value)).toBe(rotated);
    expect(await hmacHex(first, value)).toBe(expected); expect(imports).toHaveBeenCalledTimes(2);
  });
  it("shares AES imports, preserves ciphertext/decryption behavior and survives changed secrets", async () => {
    const raw = crypto.getRandomValues(new Uint8Array(32));
    const first = b64url(raw); const second = b64url(crypto.getRandomValues(new Uint8Array(32)));
    const reference = await crypto.subtle.importKey("raw", raw, "AES-GCM", false, ["encrypt", "decrypt"]);
    const imports = vi.spyOn(crypto.subtle, "importKey");
    const firstEnv = { ...env, KEY_ENC_KEY: first }; const secondEnv = { ...env, KEY_ENC_KEY: second };
    const value = "TEST licence plaintext";
    const encrypted = await Promise.all([encryptKey(value, firstEnv), encryptKey(value, firstEnv)]);
    for (const text of encrypted) {
      const [iv, ciphertext] = text.split(".");
      const expected = await crypto.subtle.encrypt({ name: "AES-GCM", iv: Uint8Array.from(fromB64(iv!)).buffer },
        reference, new TextEncoder().encode(value));
      expect(ciphertext).toBe(b64url(new Uint8Array(expected)));
      expect(await decryptKey(text, firstEnv)).toBe(value);
    }
    expect(imports).toHaveBeenCalledTimes(1);
    const rotated = await encryptKey(value, secondEnv);
    expect(await decryptKey(rotated, secondEnv)).toBe(value);
    await expect(decryptKey(rotated, firstEnv)).rejects.toThrow();
    expect(await decryptKey(encrypted[0]!, firstEnv)).toBe(value); expect(imports).toHaveBeenCalledTimes(2);
  });
});
