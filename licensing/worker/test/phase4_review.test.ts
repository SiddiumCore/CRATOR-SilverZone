import { beforeEach, expect, it } from "vitest";
import { env } from "cloudflare:test";
import report from "../../../tests/fixtures/licensing/telemetry_full_TEST.json";
import { clearDatabase, createKey, INSTALL_A, NOW, onlineBody, request } from "./helpers";

beforeEach(clearDatabase);

function stringPaths(value: unknown, path: Array<string | number> = []): Array<Array<string | number>> {
  if (typeof value === "string") return [path];
  if (value === null || typeof value !== "object") return [];
  return Object.entries(value).flatMap(([key, child]) => stringPaths(child, [...path, key]));
}

const paths = stringPaths(report);

it.each(paths.map(path => [path]))("rejects paths in report string field %j", async (path) => {
  for (const value of ["C:\\Users\\WindowsUser_TEST\\Rahul Sharma", "/home/आरव शर्मा/学校", "D:/School/Zoë 🧑‍🎓"]) {
    const injected: any = structuredClone(report);
    let parent = injected;
    for (const key of path.slice(0, -1)) parent = parent[key];
    parent[path.at(-1)!] = value;
    const response = await request("/v1/telemetry", { install: INSTALL_A, reports: [injected] });
    expect(response.status).toBe(400);
    expect(await response.text()).not.toContain("WindowsUser_TEST");
  }
  expect(await env.DB.prepare("SELECT COUNT(*) AS n FROM telemetry_daily").first("n")).toBe(0);
});

it("rejects a relative user path masquerading as a time zone", async () => {
  const key = await createKey("paid");
  expect((await request("/v1/activate", onlineBody(key.key))).status).toBe(200);
  const injected = { ...report, computer: { ...report.computer, timeZone: "Users/WindowsUser_TEST" } };
  const response = await request("/v1/telemetry", { install: INSTALL_A, reports: [injected] });
  expect(response.status).toBe(400);
  expect(await env.DB.prepare("SELECT COUNT(*) AS n FROM telemetry_daily").first("n")).toBe(0);
});

it("rejects trailing control characters in schema strings", async () => {
  const injected = { ...report, computer: { ...report.computer, cpu: "Intel Core\n" } };
  expect((await request("/v1/telemetry", { install: INSTALL_A, reports: [injected] })).status).toBe(400);
});

it("rejects additional private fields at every report object", async () => {
  const objects: Array<Array<string | number>> = [[], ["app"], ["computer"], ["computer", "screens", 0],
    ["use"], ["use", "batches"], ["use", "templates"], ["health"], ["health", "errors", 0]];
  for (const path of objects) {
    const injected: any = structuredClone(report);
    let parent = injected;
    for (const key of path) parent = parent[key];
    parent["C:\\Users\\WindowsUser_TEST"] = "आरव शर्मा";
    const response = await request("/v1/telemetry", { install: INSTALL_A, reports: [injected] });
    expect(response.status).toBe(400);
    expect(await response.text()).not.toContain("WindowsUser_TEST");
  }
});

it("stores reacceptance once when an identical renewal is retried", async () => {
  const key = await createKey("paid");
  const original = { version: "2026-10-2", privacyVersion: "2026-10-2", acceptedAt: NOW - 60, institution: "TEST School" };
  expect((await request("/v1/activate", { ...onlineBody(key.key), terms: original })).status).toBe(200);
  const next = { ...original, version: "2026-10-3", acceptedAt: NOW };
  const body = { ...onlineBody(key.key), terms: next };
  const replies = await Promise.all([request("/v1/renew", body), request("/v1/renew", body)]);
  expect(replies.map(reply => reply.status)).toEqual([200, 200]);
  const rows = (await env.DB.prepare("SELECT * FROM acceptances WHERE key_id=?1 ORDER BY id").bind(key.id).all()).results;
  expect(rows).toHaveLength(2);
  expect(rows[1]).toMatchObject({ terms_version: next.version, accepted_at: next.acceptedAt });
});
