import { describe, expect, it } from "vitest";
import { fromB64, normalizeLicenceKey, sha256, signPayload, stableStringify, CROCKFORD } from "../src/crypto";
import type { Env } from "../src/types";
import { env } from "cloudflare:test";
import envelopeFixture from "../../../tests/fixtures/licensing/envelopes_TEST.json";
import keyFixture from "../../../tests/fixtures/licensing/keys_TEST_licence.json";

const fixture = envelopeFixture as Record<string, { payload: string; sig: string; kid: string }>;

const samples = {
  lease: {
    aud: "crator", blockedVersions: ["9.9.9"], demo: null, expires: 1702592000,
    features: { ai: true, evaluateAny: true, exportTemplates: true, watermark: false },
    fp: { uuid: "11111111111111111111111111111111", disk: "22222222222222222222222222222222", guid: "", board: "" },
    install: "123e4567-e89b-42d3-a456-426614174000", issued: 1700000000,
    keyId: "k_000000000000", kid: "test-2026a", licensee: "Example School", offline: false,
    pcId: "p_000000000000", seats: 1, seatsUsed: 1, movesLeft: 2, serverTime: 1700000000, status: "active", t: "lease",
    templateKey: "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA", type: "paid", updatesUntil: 1731536000,
    v: 1, validUntil: null
  },
  ticket: {
    aud: "crator", demoEndsAt: 1700604800, expires: 1700021600, granted: 50,
    keyId: "k_000000000000", pcId: "p_000000000000", runId: "123e4567-e89b-42d3-a456-426614174001",
    scansLeft: 9950, serverTime: 1700000000, t: "ticket", ticketId: "t_000000000000", v: 1
  },
  seal: {
    aud: "crator", digest: "a".repeat(64), keyId: "k_000000000000", pcId: "p_000000000000",
    runId: "123e4567-e89b-42d3-a456-426614174001", sealedAt: 1700000300, serverTime: 1700000300,
    t: "seal", ticketId: "t_000000000000", used: 47, v: 1
  }
};

describe("wire contract", () => {
  it("signs the fixed lease, ticket and seal bytes deterministically", async () => {
    for (const [name, payload] of Object.entries(samples)) {
      expect(stableStringify(payload)).toBe(new TextDecoder().decode(fromB64(fixture[name]!.payload)));
      expect(await signPayload(payload, env as Env)).toEqual(fixture[name]!);
    }
  });

  it("verifies every fixture and rejects a one-byte payload change", async () => {
    const publicKey = await crypto.subtle.importKey("raw", Uint8Array.from(fromB64(keyFixture["test-2026a"].public_raw_b64)).buffer, "Ed25519", false, ["verify"]);
    for (const envelope of Object.values(fixture) as any[]) {
      const payload = fromB64(envelope.payload);
      expect(await crypto.subtle.verify("Ed25519", publicKey, Uint8Array.from(fromB64(envelope.sig)).buffer, Uint8Array.from(payload).buffer)).toBe(true);
      payload[payload.length - 1] = payload[payload.length - 1]! ^ 1;
      expect(await crypto.subtle.verify("Ed25519", publicKey, Uint8Array.from(fromB64(envelope.sig)).buffer, Uint8Array.from(payload).buffer)).toBe(false);
    }
  });
});

describe("licence key format", () => {
  it("normalises prefixes, spaces, dashes and Crockford lookalikes", async () => {
    const body = "0101010101010101010";
    const digest = await sha256(body);
    const normalized = body + CROCKFORD[digest[0]! & 31];
    const lookalikes = ` crtr-${normalized.slice(0, 5).replace(/0/g, "o").replace(/1/g, "i")} ${normalized.slice(5, 10).replace(/1/g, "l")}-${normalized.slice(10, 15)} ${normalized.slice(15)} `;
    expect(await normalizeLicenceKey(lookalikes)).toBe(normalized);
  });

  it("rejects wrong lengths, forbidden characters and check characters", async () => {
    await expect(normalizeLicenceKey("CRTR-ABC")).rejects.toMatchObject({ code: "key_format" });
    await expect(normalizeLicenceKey("CRTR-UAAAA-AAAAA-AAAAA-AAAAA")).rejects.toMatchObject({ code: "key_format" });
    await expect(normalizeLicenceKey("CRTR-00000-00000-00000-00000")).rejects.toMatchObject({ code: "key_format" });
  });
});
