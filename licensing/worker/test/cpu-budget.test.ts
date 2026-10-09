import { env } from "cloudflare:test";
import { beforeEach, describe, expect, it } from "vitest";
import { findPc } from "../src/db";
import {
  FP_A, INSTALL_A, NOW, VALID_REPORT, admin, clearDatabase, createKey, onlineBody, request
} from "./helpers";

beforeEach(clearDatabase);

async function insertRows(sql: string, rows: unknown[]): Promise<void> {
  for (let start = 0; start < rows.length; start += 100) {
    await env.DB.prepare(sql).bind(JSON.stringify(rows.slice(start, start + 100))).run();
  }
}

const get = async (path: string) => (await admin(path, undefined, "GET")).json<any>();
const dayOf = (seconds: number) => new Date(seconds * 1000).toISOString().slice(0, 10);
const id = (prefix: string, index: number) => prefix + String(index).padStart(12, "0");

describe("SQL telemetry aggregates", () => {
  it("matches every daily counter and ticket/report window against a direct reference", async () => {
    const keys = await Promise.all([createKey("paid"), createKey("demo"), createKey("paid")]);
    const activation = await (await request("/v1/activate", onlineBody(keys[0]!.key))).json<any>();
    expect(activation.lease).toBeDefined();
    const pc = await env.DB.prepare("SELECT id FROM pcs LIMIT 1").first<{ id: string }>();
    const reports: Array<{ install: string; day: string; keyId: string | null; report: any }> = [];
    for (let day = 0; day < 41; day++) {
      for (let install = 0; install < 80; install++) {
        const index = day * 80 + install;
        const report = structuredClone(VALID_REPORT);
        report.day = dayOf(NOW - day * 86400);
        report.app.version = index % 13 === 0 ? "" : `1.${index % 5}.0`;
        report.computer.osVersion = ["11 Pro", "10", "", "11 Home"][index % 4]!;
        report.use.sheetsRead = index % 23;
        report.use.evaluations = index % 3;
        report.use.reviewCorrections = index % 7;
        report.use.handwritingOfflineBoxes = index % 11;
        report.use.readWithAiBoxes = index % 13;
        report.use.sheetsDesigned = index % 5;
        report.use.sheetsPrinted = index % 17;
        report.use.templates = { created: index % 2, edited: index % 4 };
        report.use.exports = { xlsx: index % 3, csv: index % 5, pdf: index % 7, images: index % 2 };
        const faults = [
          { code: `ERROR_${index % 4}`, type: "ValueError", module: "agent.jobs", function: "run", count: index % 9 },
          { code: "SHARED", type: "ValueError", module: "agent.jobs", function: "run", count: index % 3 }
        ];
        report.health.errors = index % 6 === 0 ? [] : faults;
        const value: any = report;
        value.health.crashes = index % 5 === 0 ? [] : [faults[1], { ...faults[0], count: index % 7 }];
        reports.push({ install: `synthetic-${install}`, day: report.day,
          keyId: install % 4 === 3 ? null : keys[install % 3]!.id, report });
      }
    }
    await insertRows(`INSERT INTO telemetry_daily(install,day,key_id,report_json,received_at)
      SELECT json_extract(value,'$.install'),json_extract(value,'$.day'),json_extract(value,'$.keyId'),
        json_extract(value,'$.report'),${NOW} FROM json_each(?1)`, reports);
    const tickets = Array.from({ length: 3000 }, (_, index) => ({
      id: id("t_", index), keyId: keys[index % 3]!.id,
      at: NOW - (index % 41) * 86400 + (index % 3 - 1) * 1000,
      sealed: index % 3 === 0 ? 0 : 1, used: index % 4 === 0 ? null : index % 17, granted: index % 19 + 1
    }));
    await insertRows(`INSERT INTO tickets(id,key_id,pc_id,run_id,created_at,expires_at,sealed,used,granted)
      SELECT json_extract(value,'$.id'),json_extract(value,'$.keyId'),'${pc!.id}','synthetic',
        json_extract(value,'$.at'),${NOW + 86400},json_extract(value,'$.sealed'),
        json_extract(value,'$.used'),json_extract(value,'$.granted') FROM json_each(?1)`, tickets);

    // Deliberately straightforward reference: iterate reports and accumulate dictionaries.
    const referenceUsage = (days: number) => {
      const grouped = new Map<string, any>();
      for (const row of reports) {
        if (row.day < dayOf(NOW - (days - 1) * 86400)) continue;
        let day = grouped.get(row.day);
        if (!day) {
          day = { day: row.day, sheetsRead: 0, installs: new Set(),
            versions: {}, osVersions: {}, features: {}, errors: {} };
          grouped.set(row.day, day);
        }
        const value = row.report;
        const add = (group: string, name: string, count: number) => {
          day[group][name] = (day[group][name] ?? 0) + count;
        };
        day.installs.add(row.install);
        day.sheetsRead += value.use.sheetsRead;
        if (value.app.version) add("versions", value.app.version, 1);
        add("osVersions", `${value.computer.os} ${value.computer.osVersion}`.trim(), 1);
        for (const name of ["evaluations", "reviewCorrections", "handwritingOfflineBoxes",
          "readWithAiBoxes", "sheetsDesigned", "sheetsPrinted"]) add("features", name, value.use[name]);
        add("features", "templatesCreated", value.use.templates.created);
        add("features", "templatesEdited", value.use.templates.edited);
        for (const [name, count] of Object.entries(value.use.exports)) add("features", `export.${name}`, Number(count));
        for (const fault of [...value.health.errors, ...value.health.crashes]) add("errors", fault.code, fault.count);
      }
      return [...grouped.values()].sort((a, b) => a.day.localeCompare(b.day))
        .map(({ installs, ...day }) => ({ ...day, activeInstalls: installs.size }));
    };
    const referenceScans = (since: number) => {
      const grouped = new Map<string, { reports: number; tickets: number }>();
      const group = (key: string | null, day: string) => {
        const name = `${key}:${day}`;
        if (!grouped.has(name)) grouped.set(name, { reports: 0, tickets: 0 });
        return grouped.get(name)!;
      };
      for (const row of reports) {
        if (row.day >= dayOf(since)) group(row.keyId, row.day).reports += row.report.use.sheetsRead;
      }
      for (const row of tickets) {
        if (row.at >= since) group(row.keyId, dayOf(row.at)).tickets += row.sealed ? row.used ?? 0 : row.granted;
      }
      return [...grouped.values()].reduce((sum, row) => sum + Math.max(row.reports, row.tickets), 0);
    };
    for (const days of [1, 7, 30, 400]) {
      expect(await get(`/admin/api/usage?days=${days}`)).toEqual({ days, serverTime: NOW, usage: referenceUsage(days) });
    }
    expect(await get("/admin/api/overview")).toEqual({
      keys: { "paid.active": 2, "demo.active": 1 }, activeSeats: 1, activePaidPcs: 1, activeDemos: 0,
      demoRequestsNew: 0, activations: { days7: 1, days30: 1 }, scans: {
        today: referenceScans(Math.floor(NOW / 86400) * 86400),
        days7: referenceScans(NOW - 7 * 86400), days30: referenceScans(NOW - 30 * 86400)
      }
    });
    const exported = [];
    let offset: number | null = 0;
    do {
      const page = await get(`/admin/api/export?table=usage&limit=7&offset=${offset}`);
      exported.push(...page.rows);
      offset = page.next;
    } while (offset !== null);
    expect(exported).toEqual(referenceUsage(30));
  });

  it("returns empty aggregates without fabricated days", async () => {
    expect((await get("/admin/api/usage")).usage).toEqual([]);
    expect((await get("/admin/api/overview")).scans).toEqual({ today: 0, days7: 0, days30: 0 });
  });
});

describe("bounded requests", () => {
  it.each([0, 101, 1000, 10000])("rejects key count %s before creating or auditing anything", async count => {
    expect((await admin("/admin/api/keys", { type: "paid", count })).status).toBe(400);
    expect(await env.DB.prepare("SELECT COUNT(*) AS n FROM keys").first()).toEqual({ n: 0 });
    expect(await env.DB.prepare("SELECT COUNT(*) AS n FROM audit").first()).toEqual({ n: 0 });
  });

  it("uploads all 31 reports in one bounded SQL insert and rejects report 32", async () => {
    const key = await createKey("paid");
    await request("/v1/activate", onlineBody(key.key));
    const reports = Array.from({ length: 31 }, (_, index) => ({
      ...VALID_REPORT, day: dayOf(NOW - index * 86400)
    }));
    expect(await (await request("/v1/telemetry", { install: INSTALL_A, reports })).json())
      .toEqual({ ok: true, accepted: 31 });
    const stored = await env.DB.prepare("SELECT day,report_json FROM telemetry_daily ORDER BY day").all<any>();
    expect(stored.results.map(row => JSON.parse(row.report_json))).toEqual([...reports].reverse());
    expect((await request("/v1/telemetry", { install: INSTALL_A, reports: [...reports, reports[0]] })).status).toBe(400);
  });

  it("ranks thousands of PCs sharing one fingerprint part in SQL", async () => {
    const rows = Array.from({ length: 1500 }, (_, index) => ({
      id: id("p_", index), disk: index.toString(16).padStart(32, "0")
    }));
    await insertRows(`INSERT INTO pcs(id,fp_uuid,fp_disk,template_key,first_seen,last_seen)
      SELECT json_extract(value,'$.id'),'${FP_A.uuid}',json_extract(value,'$.disk'),'synthetic',0,0
      FROM json_each(?1)`, rows);
    expect(await findPc(env, FP_A)).toBeNull();
    await env.DB.prepare("UPDATE pcs SET fp_disk=?1 WHERE id=?2").bind(FP_A.disk, id("p_", 1234)).run();
    expect((await findPc(env, FP_A))?.id).toBe(id("p_", 1234));
  });

  it("pages every large table, key/PC history, requests, releases and audit", async () => {
    const rows = Array.from({ length: 1105 }, (_, index) => ({
      id: id("k_", index), hash: index.toString(16).padStart(64, "0"), pc: id("p_", index), request: id("d_", index)
    }));
    await insertRows(`INSERT INTO keys(id,key_hash,key_enc,type,created_at,updated_at)
      SELECT json_extract(value,'$.id'),json_extract(value,'$.hash'),'synthetic','paid',0,0 FROM json_each(?1)`, rows);
    await insertRows(`INSERT INTO pcs(id,template_key,first_seen,last_seen)
      SELECT json_extract(value,'$.pc'),'synthetic',0,0 FROM json_each(?1)`, rows);
    await insertRows(`INSERT INTO seats(key_id,pc_id,install,activated_at,last_seen)
      SELECT '${rows[0]!.id}',json_extract(value,'$.pc'),'synthetic',0,0 FROM json_each(?1)`, rows);
    await insertRows(`INSERT INTO seats(key_id,pc_id,install,activated_at,last_seen)
      SELECT json_extract(value,'$.id'),'${rows[0]!.pc}','synthetic',0,0
      FROM json_each(?1) WHERE json_extract(value,'$.id')<>'${rows[0]!.id}'`, rows);
    await insertRows(`INSERT INTO demo_requests(id,name,school,email,phone,message,created_at,updated_at)
      SELECT json_extract(value,'$.request'),'Synthetic','','','','',0,0 FROM json_each(?1)`, rows);
    await insertRows(`INSERT INTO audit(actor,action,at,changes_json)
      SELECT 'synthetic','test',0,'{}' FROM json_each(?1)`, rows);
    for (const table of ["keys", "pcs", "seats", "demo_requests"]) {
      const first = await get(`/admin/api/export?table=${table}`);
      expect(first.rows).toHaveLength(500);
      expect(first.next).toBe(500);
      const all = [];
      let offset: number | null = 0;
      do {
        const page = await get(`/admin/api/export?table=${table}&limit=1000&offset=${offset}`);
        expect(page.rows.length).toBeLessThanOrEqual(1000);
        all.push(...page.rows);
        offset = page.next;
      } while (offset !== null);
      expect(all).toHaveLength(table === "seats" ? 2209 : 1105);
      expect(new Set(all.map(row => JSON.stringify(row))).size).toBe(all.length);
      const csv = await admin(`/admin/api/export?table=${table}&format=csv&limit=1000`, undefined, "GET");
      expect(csv.headers.get("X-Next-Offset")).toBe("1000");
      const last = await admin(`/admin/api/export?table=${table}&format=csv&offset=100000`, undefined, "GET");
      expect(last.headers.has("X-Next-Offset")).toBe(false);
      expect(await last.text()).toBe("\r\n");
    }
    const detail = await get(`/admin/api/keys/${rows[0]!.id}`);
    expect(detail.seats).toHaveLength(100);
    expect(detail.seatsNext).toBe(100);
    const lastSeats = await get(`/admin/api/keys/${rows[0]!.id}?seatsOffset=1100`);
    expect(lastSeats.seats).toHaveLength(5);
    expect(lastSeats.seatsNext).toBeNull();
    expect((await get(`/admin/api/pcs/${rows[0]!.pc}`)).seats).toHaveLength(100);
    expect((await get(`/admin/api/pcs/${rows[0]!.pc}?offset=1100`)).next).toBeNull();
    expect((await get("/admin/api/demo-requests")).requests).toHaveLength(100);
    expect((await get("/admin/api/demo-requests?offset=1100")).requests).toHaveLength(5);
    expect((await get("/admin/api/audit?limit=1000")).audit).toHaveLength(1000);
    expect((await get("/admin/api/keys?limit=1000")).keys).toHaveLength(1000);
    await insertRows(`INSERT INTO releases_policy(version,state,updated_at)
      SELECT json_extract(value,'$.id'),'allowed',0 FROM json_each(?1)`, rows);
    expect((await get("/admin/api/releases")).releases).toHaveLength(100);
    expect((await get("/admin/api/releases?offset=1100")).releases).toHaveLength(5);
  });

  it.each(["limit=1001", "limit=0", "offset=-1", "offset=1.5"])("rejects invalid paging %s", async query => {
    for (const route of ["export?table=keys&", "demo-requests?", "releases?", "audit?", "keys?"]) {
      expect((await admin(`/admin/api/${route}${query}`, undefined, "GET")).status).toBe(400);
    }
  });

  it("caps blocked releases atomically and fails closed for an oversized legacy policy", async () => {
    const rows = Array.from({ length: 100 }, (_, index) => ({ version: `1.${index}.0` }));
    await insertRows(`INSERT INTO releases_policy(version,state,updated_at)
      SELECT json_extract(value,'$.version'),'blocked',0 FROM json_each(?1)`, rows);
    expect((await admin("/admin/api/releases", { version: "2.0.0", state: "blocked" }, "PUT")).status).toBe(409);
    expect(await env.DB.prepare("SELECT COUNT(*) AS n FROM audit").first()).toEqual({ n: 0 });
    expect((await admin("/admin/api/releases", { version: "1.0.0", state: "allowed" }, "PUT")).status).toBe(200);
    expect((await admin("/admin/api/releases", { version: "2.0.0", state: "blocked" }, "PUT")).status).toBe(200);
    const key = await createKey("paid");
    expect((await request("/v1/activate", onlineBody(key.key))).status).toBe(200);
    await env.DB.prepare("INSERT INTO releases_policy VALUES('3.0.0','blocked',0)").run();
    expect((await request("/v1/renew", onlineBody(key.key))).status).toBe(409);
  });
});
