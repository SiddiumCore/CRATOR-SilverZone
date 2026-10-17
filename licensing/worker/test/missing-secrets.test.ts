import { env } from "cloudflare:test";
import { describe, expect, it, vi } from "vitest";
import worker from "../src/index";
import type { Env } from "../src/types";

const routes = [
  ["api.test", "POST", "/v1/shop/orders"], ["api.test", "POST", "/v1/shop/status"],
  ["api.test", "POST", "/v1/shop/cashfree"], ["api.test", "OPTIONS", "/v1/shop/orders"],
  ["api.test", "OPTIONS", "/v1/shop/status"], ["admin.test", "GET", "/admin/api/orders"],
  ["admin.test", "GET", "/admin/api/orders/export.csv"],
  ["admin.test", "POST", "/admin/api/orders/CRT00000000000000000000/reconcile"],
  ["admin.test", "POST", "/admin/api/orders/CRT00000000000000000000/email"],
  ["api.test", "POST", "/v1/activate"],
  ["api.test", "POST", "/v1/renew"],
  ["api.test", "POST", "/v1/deactivate"],
  ["api.test", "POST", "/v1/demo/ticket"],
  ["api.test", "POST", "/v1/demo/seal"],
  ["api.test", "POST", "/v1/telemetry"],
  ["api.test", "POST", "/v1/offline/activate"],
  ["api.test", "POST", "/v1/demo/start"],
  ["api.test", "OPTIONS", "/v1/offline/activate"],
  ["admin.test", "GET", "/"],
  ["admin.test", "GET", "/assets/app.js"],
  ["admin.test", "GET", "/admin/api/overview"],
  ["admin.test", "GET", "/admin/api/settings"],
  ["admin.test", "GET", "/admin/api/keys"],
  ["admin.test", "POST", "/admin/api/keys"],
  ["admin.test", "GET", "/admin/api/keys/k_000000000001"],
  ["admin.test", "PATCH", "/admin/api/keys/k_000000000001"],
  ["admin.test", "POST", "/admin/api/keys/k_000000000001/convert"],
  ["admin.test", "POST", "/admin/api/keys/k_000000000001/reveal"],
  ["admin.test", "POST", "/admin/api/keys/k_000000000001/replace"],
  ["admin.test", "POST", "/admin/api/keys/k_000000000001/seats/p_000000000001/deactivate"],
  ["admin.test", "GET", "/admin/api/pcs/p_000000000001"],
  ["admin.test", "POST", "/admin/api/pcs/p_000000000001/allow-demo"],
  ["admin.test", "GET", "/admin/api/usage"],
  ["admin.test", "GET", "/admin/api/releases"],
  ["admin.test", "PUT", "/admin/api/releases"],
  ["admin.test", "GET", "/admin/api/audit"],
  ["admin.test", "GET", "/admin/api/export?table=keys"],
];

describe.each(["SIGNING_KEYS", "KEY_PEPPER", "KEY_ENC_KEY"] as const)("missing %s", (secret) => {
  it.each(routes)("refuses %s %s %s before database or asset access", async (host, method, path) => {
    const prepare = vi.fn(() => { throw new Error("Database must not be reached"); });
    const assetFetch = vi.fn(() => { throw new Error("Assets must not be reached"); });
    const missing = { ...env, [secret]: undefined, DB: { prepare }, ASSETS: { fetch: assetFetch } } as unknown as Env;
    const request = new Request(`https://${host}${path}`, {
      method,
      headers: { "Content-Type": "application/json", "X-Dev-Admin": "owner@test.invalid", Origin: "https://site.test" },
      body: ["POST", "PUT", "PATCH"].includes(method) ? "{}" : undefined,
    });
    const response = await worker.fetch(request, missing);
    expect(response.status).toBe(503);
    expect(prepare).not.toHaveBeenCalled();
    expect(assetFetch).not.toHaveBeenCalled();
  });
});
