import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import vm from "node:vm";
const script = readFileSync(new URL("../CRATOR_Admin_Sync.gs", import.meta.url), "utf8");
function sandbox(options = {}) {
  const logs = [], writes = [], fetches = [], triggers = [];
  const tabs = ["keys", "pcs", "seats", "usage",
    "demo_requests"].map((name, i) => ({ getName: () => name, getSheetId: () => i + 1, getMaxRows: () => 5, getMaxColumns: () => 5 }));
  const log = { getLastRow: () => logs.length, appendRow: (row) => logs.push(row), deleteRows: () => {
  } };
  const book = { getSheets: () => tabs, getSheetByName: (name) => name === "Sync log" ? log
    : tabs.find((tab) => tab.getName() === name), insertSheet: () => log, getId: () => "synthetic-sheet" };
  const ui = { createMenu: () => ({ addItem() {
    return this;
  }, addToUi() {
  } }), alert: () => {
  } };
  const properties = { ADMIN_HOST: "admin.crator.in", "CF-Access-Client-Id": "synthetic-client",
    "CF-Access-Client-Secret": "synthetic-token", ...options.properties };
  const context = vm.createContext({
    Date: options.Date ?? Date,
    JSON,
    Number,
    Error,
    SpreadsheetApp: { getActiveSpreadsheet: () => book, getUi: () => ui },
    PropertiesService: { getScriptProperties: () => ({ getProperty: (name) => properties[name] }) },
    LockService: { getScriptLock: () => ({ tryLock: () => options.lock !== false, releaseLock: () => {
    } }) },
    UrlFetchApp: { fetchAll: (requests) => {
      fetches.push(requests);
      if (options.network) throw new Error("PROVIDER_SECRET");
      assert.equal(writes.length, 0, 'No tab write while a page is still being fetched');
      return requests.map(item => {
        const url = new URL(item.url);
        const table = url.searchParams.get('table');
        const index = tabs.findIndex(tab => tab.getName() === table);
        const offset = Number(url.searchParams.get('offset'));
        const rows = options.pageRows?.[table] ?? options.rows ?? [{ id: 'safe', notes: '=1+1', created_at: 1800000000 }];
        const size = options.pageSize ?? 500;
        const page = rows.slice(offset, offset + size);
        const next = offset + size < rows.length ? offset + size : null;
        return {
          getResponseCode: () => options.statusIndex === index || (options.lateFailure && offset > 0) ? 403 : 200,
          getContentText: () => options.badIndex === index ? 'not-json' : JSON.stringify({
            table, rows: page, next: options.invalidNext ? offset : next
          })
        };
      });
    } },
    Sheets: { Spreadsheets: { batchUpdate: (body, id) => {
      if (options.writeFailure) throw new Error("PROVIDER_SECRET");
      writes.push({ body, id });
    } } },
    ScriptApp: { getProjectTriggers: () => [], deleteTrigger: () => {
    }, newTrigger: () => ({ timeBased() {
      return this;
    }, everyDays() {
      return this;
    }, atHour() {
      return this;
    }, create() {
      triggers.push("daily");
    } }) }
  });
  vm.runInContext(script, context);
  return { context, logs, writes, fetches, triggers };
}
const plain = (value) => JSON.parse(JSON.stringify(value));
test("rows transform has stable union columns, padded cells and a last-sync row", () => {
  const { context } = sandbox();
  const rows = plain(context.rowsToSheet([{ id: "a", created_at: 18e8 }, { id: "b", notes: "note" }], "now"));
  assert.deepEqual(rows,
    [["Last synced (UTC)", "now", ""], ["id", "created_at", "notes"], ["a", "2027-01-15T08:00:00.000Z", ""], ["b", "", "note"]]);
});
test("empty tables retain headers and sync time",
  () => assert.deepEqual(plain(sandbox().context.rowsToSheet([], "now")), [["Last synced (UTC)", "now"], ["No records", ""]]));
test("dates, booleans, objects and numbers remain safe and readable", () => {
  const { context } = sandbox();
  assert.equal(context.sheetCell(0, "moves_reset_at"), "1970-01-01T00:00:00.000Z");
  assert.equal(context.sheetCell(null, "valid_until"), "");
  assert.equal(context.sheetCell(true, "active"), true);
  assert.equal(context.sheetCell(25, "seats"), 25);
  assert.equal(context.sheetCell({ xlsx: 1 }, "features"), '{"xlsx":1}');
  for (const value of [-1, 1.5, "1800000000", NaN]) assert.throws(() => context.sheetCell(value, "created_at"));
  assert.throws(() => context.sheetCell(Infinity, "seats"));
});
test("escapes formula-like text exactly once, including Worker CSV escaped values", () => {
  const { context } = sandbox();
  for (const value of ["=1+1", "+1", "-1", "@SUM(1)", "	=1", "\r @SUM(1)"]) assert.equal(context.safeSheetText(value), "'" + value);
  for (const value of ["'=1+1", "school", "", "'	=1"]) assert.equal(context.safeSheetText(value), value);
  assert.deepEqual(plain(context.asEnteredValue("=1+1")), { stringValue: "=1+1" });
});
test("rejects malformed rows before any write", () => {
  const { context } = sandbox();
  for (const rows of [null, {}, [null], [[]], ["bad"]]) assert.throws(() => context.rowsToSheet(rows, "now"));
});
test("successful sync fetches five read-only routes and writes one atomic batch", () => {
  const state = sandbox();
  state.context.syncCrator();
  assert.equal(state.fetches.length, 1);
  assert.equal(state.fetches[0].length, 5);
  assert.ok(state.fetches[0].every((item) => item.url.includes("/admin/api/export?table=") && item.method === "get"
    && item.followRedirects === false));
  assert.equal(state.writes.length, 1);
  const requests = state.writes[0].body.requests;
  assert.equal(requests.filter((item) => item.updateCells).length, 5);
  assert.equal(requests.find((item) => item.updateCells).updateCells.range.endRowIndex, 5);
  assert.ok(state.logs.at(-1)[1].includes("successfully"));
});
for (const [name,
  options] of Object.entries({ accessDenied: { statusIndex: 3 }, badJson: { badIndex: 4 },
    network: { network: true }, writeFailure: { writeFailure: true },
      missingSecret: { properties: { "CF-Access-Client-Secret": "" } }, locked: { lock: false },
        invalidDates: { rows: [{ created_at: -1 }] } })) test(`${name} keeps tabs and logs a clear error without secrets`,
  () => {
  const state = sandbox(options);
  state.context.syncCrator();
  assert.equal(state.writes.length, 0);
  assert.ok(state.logs.at(-1)[1].length > 15);
  assert.ok(!JSON.stringify(state.logs).includes("PROVIDER_SECRET"));
  assert.ok(!JSON.stringify(state.logs).includes("synthetic-token"));
});
test("deadline stops the write after a slow network result", () => {
  let call = 0;
  class FakeDate extends Date {
    static now() {
      return call++ === 0 ? 1e3 : 5e5;
    }
  }
  const state = sandbox({ Date: FakeDate });
  state.context.syncCrator();
  assert.equal(state.writes.length, 0);
  assert.ok(state.logs.at(-1)[1].includes("too long"));
});
test("menu and daily trigger can be set up", () => {
  const state = sandbox();
  state.context.onOpen();
  state.context.installDailyTrigger();
  assert.equal(state.triggers.length, 1);
});

test('fetches all pages of different table lengths before one atomic write', () => {
  const pageRows = Object.fromEntries(['keys', 'pcs', 'seats', 'usage', 'demo_requests'].map((table, index) => [
    table, Array.from({ length: index * 3 + 1 }, (_, row) => ({ id: table + row, count: row }))
  ]));
  const state = sandbox({ pageRows, pageSize: 2 });
  state.context.syncCrator();
  assert.equal(state.fetches.length, 7);
  assert.deepEqual(state.fetches.map(round => round.length), [5, 4, 3, 3, 2, 1, 1]);
  assert.equal(state.writes.length, 1);
  const tabs = state.writes[0].body.requests.filter(item => item.updateCells);
  for (let index = 0; index < tabs.length; index++) {
    const rows = tabs[index].updateCells.rows.slice(2);
    const expected = Object.values(pageRows)[index];
    assert.equal(rows.length, expected.length);
    assert.deepEqual(plain(rows.map(row => row.values[0].userEnteredValue.stringValue)), expected.map(row => row.id));
  }
});
for (const options of [{ lateFailure: true }, { invalidNext: true }]) {
  test('later page failure or invalid offset keeps every old tab', () => {
    const state = sandbox({ rows: [{ id: 'a' }, { id: 'b' }], pageSize: 1, ...options });
    state.context.syncCrator();
    assert.equal(state.writes.length, 0);
    assert.ok(state.logs.at(-1)[1].includes('Previous tabs were kept'));
  });
}
