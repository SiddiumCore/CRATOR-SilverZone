import { beforeEach, describe, expect, it, vi } from "vitest";
import { env } from "cloudflare:test";
import worker from "../src/index";
import { NOW, admin, clearDatabase } from "./helpers";
import { api, page } from "../admin-ui/shared.js";
import { overviewPage } from "../admin-ui/overview.js";

vi.mock("../admin-ui/shared.js", () => ({
  api: vi.fn(), esc: (value) => String(value), number: (value) => Number(value).toLocaleString("en-IN"),
  page: { clientWidth: 1280, innerHTML: "", querySelector: () => null }, table: () => "", title: () => ""
}));

beforeEach(async () => {
  await clearDatabase();
  vi.clearAllMocks();
  page.innerHTML = "";
});

describe("free-demo overview notices", () => {
  it.each([3, 4, 5, 6])("reports and renders %s starts against a cap of 5", async day => {
    const created = await (await admin("/admin/api/keys", { type: "demo", count: day + 1, customer: {} })).json();
    await env.DB.prepare("UPDATE keys SET origin='app'").run();
    // Starts exactly 24 hours old no longer occupy the rolling cap.
    await env.DB.prepare("UPDATE keys SET created_at=?1 WHERE id=?2").bind(NOW - 86400, created.keys[0].id).run();
    const response = await worker.fetch(new Request("https://admin.test/admin/api/overview", {
      headers: { "X-Test-Now": String(NOW), "X-Dev-Admin": "owner@test.invalid" }
    }), { ...env, DEMO_STARTS_PER_DAY: "5" });
    expect(response.status).toBe(200);
    const overview = await response.json();
    expect(overview.demosStarted).toEqual({ day, days7: day + 1, days30: day + 1 });
    expect(overview.demoStartsPerDay).toBe(5);
    api.mockImplementation(async route => route === "overview" ? overview : { serverTime: NOW, usage: [] });
    await overviewPage();
    if (day >= 5) {
      expect(page.innerHTML).toContain('class="warning" role="alert"><strong>Free demo limit reached: new free demos are paused until today\'s starts pass 24 hours. Running demos and licences are not affected.</strong>');
      expect(page.innerHTML).not.toContain("Raise DEMO_STARTS_PER_DAY");
    } else if (day === 4) {
      expect(page.innerHTML).toContain('class="warning" role="status">Free demos today: 4 of 5. New free demos pause when the limit is reached; running demos and licences are not affected. Raise DEMO_STARTS_PER_DAY in the server settings if this is genuine demand.');
      expect(page.innerHTML).not.toContain("Free demo limit reached");
    } else {
      expect(page.innerHTML).not.toContain('class="warning"');
    }
  });
});
