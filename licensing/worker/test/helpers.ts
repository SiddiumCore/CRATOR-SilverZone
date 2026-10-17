import { env, SELF } from "cloudflare:test";
import { expect } from "vitest";

export const NOW = 1_800_000_000;
export const INSTALL_A = "123e4567-e89b-42d3-a456-426614174000";
export const INSTALL_B = "123e4567-e89b-42d3-a456-426614174001";
export const RUN_A = "123e4567-e89b-42d3-a456-426614174010";

export const FP_A = {
  uuid: "11111111111111111111111111111111",
  disk: "22222222222222222222222222222222",
  guid: "33333333333333333333333333333333",
  board: "44444444444444444444444444444444"
};
export const FP_B = {
  uuid: "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
  disk: "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
  guid: "cccccccccccccccccccccccccccccccc",
  board: "dddddddddddddddddddddddddddddddd"
};

export const APP = { version: "1.2.3", build: "test", platform: "win-x64" };
export const OS = { name: "windows", version: "11", build: "26100" };
export const VM = { is: false, vendor: "" };

const TABLES = ["invoices", "invoice_counters", "order_events", "orders", "acceptances", "audit", "releases_policy", "telemetry_daily", "tickets", "seat_events", "seats", "seat_installs", "pcs", "keys", "rate_limits"];

export async function clearDatabase(): Promise<void> {
  for (const table of TABLES) await env.DB.prepare(`DELETE FROM ${table}`).run();
}

export async function request(path: string, body: unknown, init: { host?: string; headers?: Record<string, string>; method?: string } = {}): Promise<Response> {
  const host = init.host ?? "api.test";
  return SELF.fetch(`https://${host}${path}`, {
    method: init.method ?? "POST",
    headers: { "Content-Type": "application/json", "X-Test-Now": String(NOW), "CF-Connecting-IP": "192.0.2.5", ...init.headers },
    body: init.method === "GET" ? undefined : JSON.stringify(body)
  });
}

export async function admin(path: string, body?: unknown, method = "POST"): Promise<Response> {
  return request(path, body ?? {}, { host: "admin.test", method, headers: { "X-Dev-Admin": "owner@test.invalid" } });
}

export async function createKey(type: "demo" | "paid", extra: Record<string, unknown> = {}): Promise<{ id: string; key: string; type: string }> {
  const response = await admin("/admin/api/keys", { type, count: 1, customer: {}, ...extra });
  expect(response.status).toBe(201);
  return (await response.json<{ keys: Array<{ id: string; key: string; type: string }> }>()).keys[0]!;
}

export function onlineBody(key: string, fp = FP_A, install = INSTALL_A): Record<string, unknown> {
  return { key, install, fp, vm: VM, app: APP, os: OS };
}

export function decodeEnvelope(envelope: { payload: string }): any {
  const value = envelope.payload.replace(/-/g, "+").replace(/_/g, "/");
  return JSON.parse(atob(value + "=".repeat((4 - value.length % 4) % 4)));
}

export const VALID_REPORT = {
  day: "2027-01-15",
  app: { version: "1.2.3", build: "stable-1", channel: "stable" },
  computer: {
    os: "windows", osVersion: "11 Pro", osBuild: "26100", cpu: "Intel Core i7-12700",
    cores: 20, ramGb: 32, gpu: "Intel UHD 770", screens: [{ width: 1920, height: 1080 }],
    language: "en-IN", timeZone: "Asia/Kolkata", vm: false, vmVendor: ""
  },
  use: {
    appStarts: 1, minutesOpen: 60, batches: { started: 2, finished: 1, failed: 1, cancelled: 0 },
    sheetsRead: 100, sheetsPerMinuteMedian: 42.5, reviewCorrections: 3, evaluations: 1,
    templates: { created: 1, edited: 2 }, fieldKinds: { bubbleGroups: 10, codes: 2, boxedDigits: 3, handwritingBoxes: 4 },
    handwritingOfflineBoxes: 3, readWithAiBoxes: 2, exports: { xlsx: 1, csv: 1, pdf: 0, images: 0 },
    sheetsDesigned: 1, sheetsPrinted: 10, guideChapters: ["getting-started"]
  },
  health: {
    errors: [{ code: "READ_FAILED", type: "ValueError", module: "agent.jobs", function: "run", count: 1 }],
    crashes: [], startupMs: 1200, peakMemoryMb: 512, updateChecks: { ok: 1, failed: 0 },
    updateInstalls: { ok: 0, failed: 0 }, daysOffline: 0,
    licenceStateChanges: { unlicensed: 0, demo: 1, licensed: 0, readonly: 0, tampered: 0 }
  }
};

export const TERMS = { version: "2026-10-2", privacyVersion: "2026-10-2", acceptedAt: NOW, institution: "TEST School" };
export const CONTACT = { name: "TEST Person", email: "person@school.test", phone: "+91 98765 43210" };
export function demoBody(fp = FP_A, install = INSTALL_A): Record<string, unknown> {
  return { install, fp, vm: VM, app: APP, os: OS, terms: TERMS, contact: CONTACT };
}
