import { test } from "node:test";
import assert from "node:assert/strict";
import { fileURLToPath } from "node:url";
import { createRequire } from "node:module";
import { checkConfig, namesFromList, ranges, run } from "../check_deploy.mjs";
const publicKeys = {
  "lic-2026a": "sjUyNzBbksWToCil46CqoDlDNBSA2d5e0ob574Q+15Y=",
  "lic-2026b": "FzSgazNSmhp99f6sfk4wqSkhiA0R1ma5nt63MbRdej4="
};
const config = { vars: { INVOICES_ON: "false", SHOP_OPEN: "false", CASHFREE_MODE: "production", CASHFREE_API_VERSION: "2026-01-01",
  SHOP_SITE_ORIGIN: "https://crator.in", SHOP_API_ORIGIN: "https://api.crator.in", SHOP_PRICE_INR_PAISE: "3800000", SHOP_PRICE_USD_CENTS: "49900", ENVIRONMENT: "production", ACTIVE_KID: "lic-2026a", LEASE_VERIFY_KEYS: JSON.stringify(publicKeys), LEASE_DAYS: "30",
  PAID_LEASE_DAYS: "36500", OFFLINE_DAYS: "36500", DEMO_SCANS: "10000", DEMO_VM_SCANS: "1000", DEMO_DAYS: "7", DEMO_STARTS_PER_DAY: "300", DEMO_MAX_TICKET: "100000",
    DEFAULT_MOVES: "2", ADMIN_HOST: "admin.crator.in", SITE_ORIGIN: "https://crator.in",
      ACCESS_TEAM_DOMAIN: "crator.cloudflareaccess.com", ACCESS_AUD: "abc123", ADMIN_EMAILS: "owner@crator.in",
        EXPORT_CLIENT_IDS: "abc123.access" },
  d1_databases: [{ binding: "DB", database_id: "e7bd3b82-805c-4b62-b2cc-cc1e63d07df2" }] };
const secrets = ["SIGNING_KEYS", "KEY_PEPPER", "KEY_ENC_KEY"];
const changed = (name, value) => ({ ...config, vars: { ...config.vars, [name]: value } });

const invoiceConfig = { ...config, vars: { ...config.vars, INVOICES_ON: "true", SELLER_LEGAL_NAME: "TEST Seller Ltd",
  SELLER_TRADE_NAME: "TEST Trade", SELLER_ADDRESS: "1 TEST Road, Delhi 110001", SELLER_GSTIN: "07AALCD5390G1ZF",
  SELLER_STATE_CODE: "07", SELLER_EMAIL: "seller@crator.in", INVOICE_SAC: "997331", INVOICE_PREFIX: "CRT",
  INVOICE_LUT_ARN: "" } };
const invoiceChanged = (name, value) => ({ ...invoiceConfig, vars: { ...invoiceConfig.vars, [name]: value } });

test("invoice switch defaults off and accepts CA-confirmed configuration with optional LUT", () => {
  assert.deepEqual(checkConfig(config, secrets), []);
  assert.deepEqual(checkConfig(invoiceConfig, secrets), []);
  assert.deepEqual(checkConfig(invoiceChanged("INVOICE_LUT_ARN", "TEST-LUT-ARN"), secrets), []);
  for (const value of [undefined, "", "TRUE", true, false]) {
    assert.ok(checkConfig(changed("INVOICES_ON", value), secrets).some(error => error.startsWith("INVOICES_ON")));
  }
});
for (const name of ["SELLER_LEGAL_NAME", "SELLER_TRADE_NAME", "SELLER_ADDRESS", "SELLER_GSTIN", "SELLER_STATE_CODE", "SELLER_EMAIL"]) {
  test(`invoicing refuses missing or non-printable ${name}`, () => {
    for (const value of [undefined, "", " ", "TEST\nTEXT", "TEST 学校", "A".repeat(301), 123]) {
      assert.ok(checkConfig(invoiceChanged(name, value), secrets).some(error => error.includes(name)));
    }
  });
}
test("invoicing refuses GSTIN checksum, syntax and state mismatches", () => {
  for (const value of ["07AALCD5390G1ZA", "07aalcd5390g1zf", "27AALCD5390G1ZF", "07AALCD5390G1Z"]) {
    assert.ok(checkConfig(invoiceChanged("SELLER_GSTIN", value), secrets).some(error => error.startsWith("SELLER_GSTIN")));
  }
  for (const value of ["27", "7", "00", "99"]) assert.ok(checkConfig(invoiceChanged("SELLER_STATE_CODE", value), secrets).length);
  assert.ok(checkConfig(invoiceChanged("SELLER_EMAIL", "invalid"), secrets).some(error => error.startsWith("SELLER_EMAIL")));
});
test("invoicing requires a CA-confirmed 4 to 8 digit SAC", () => {
  for (const value of [undefined, "", "123", "123456789", "99733A", " 997331", 997331]) {
    assert.ok(checkConfig(invoiceChanged("INVOICE_SAC", value), secrets).some(error => error.startsWith("INVOICE_SAC")));
  }
  for (const value of ["1234", "997331", "12345678"]) assert.deepEqual(checkConfig(invoiceChanged("INVOICE_SAC", value), secrets), []);
});
test("invoicing requires a 1 to 4 uppercase letter prefix", () => {
  for (const value of [undefined, "", "ABCDE", "crt", "A/", "A1", "A-", " A", 123]) {
    assert.ok(checkConfig(invoiceChanged("INVOICE_PREFIX", value), secrets).some(error => error.startsWith("INVOICE_PREFIX")));
  }
  for (const value of ["A", "CRTX"]) assert.deepEqual(checkConfig(invoiceChanged("INVOICE_PREFIX", value), secrets), []);
});
test("LUT is optional but must be printable when supplied", () => {
  for (const value of ["TEST\nLUT", "TEST 学校", "A".repeat(101), " TEST-LUT "]) {
    assert.ok(checkConfig(invoiceChanged("INVOICE_LUT_ARN", value), secrets).some(error => error.startsWith("INVOICE_LUT_ARN")));
  }
});
test("reads a production TOML sample and secret names offline",
  () => assert.deepEqual(run(fileURLToPath(new URL("production.toml", import.meta.url)),
    fileURLToPath(new URL("secret-names.json", import.meta.url))),
    []));
test("accepts the repository production config with lifetime defaults offline", () => {
  assert.deepEqual(run(fileURLToPath(new URL("../../worker/wrangler.toml", import.meta.url)),
    fileURLToPath(new URL("secret-names.json", import.meta.url))), []);
});
test("refuses the repository's top-level placeholder config", () => {
  const require = createRequire(new URL("../../worker/package.json", import.meta.url));
  const { unstable_readConfig } = require("wrangler");
  const placeholders = unstable_readConfig({ config: fileURLToPath(new URL("../../worker/wrangler.toml", import.meta.url)) });
  assert.ok(checkConfig(placeholders, secrets).length >= 7);
});
test("refuses placeholder and missing production D1", () => {
  for (const db of [undefined, "00000000-0000-0000-0000-000000000000",
    "placeholder"]) assert.ok(checkConfig({ ...config, d1_databases: db ? [{ binding: "DB", database_id: db }] : [] }, secrets).length);
});
for (const kid of ["test-2026a", "TEST-2026a", "replace-before-deploy", ""]) test(`refuses ACTIVE_KID ${kid || "empty"}`,
  () => assert.ok(checkConfig(changed("ACTIVE_KID", kid), secrets).length));
for (const [name, [min, max]] of Object.entries(ranges)) {
  test(`${name} range and numeric syntax`, () => {
    for (const value of [min - 1, max + 1, "NaN", "1.5", "Infinity", "",
      null]) assert.ok(checkConfig(changed(name, value), secrets).some((error) => error.startsWith(name)));
  });
}
for (const name of ["ADMIN_HOST", "SITE_ORIGIN", "ACCESS_TEAM_DOMAIN", "ACCESS_AUD", "ADMIN_EMAILS", "EXPORT_CLIENT_IDS"]) {
  test(`${name} refuses empty and development values`, () => {
    for (const value of ["", "dev-token", "test-token", "owner@example.invalid", "localhost",
      "replace-before-deploy"]) assert.ok(checkConfig(changed(name, value), secrets).length);
  });
}
test("requires every secret name and rejects files containing values", () => {
  for (const name of secrets) assert.ok(checkConfig(config, secrets.filter((item) => item !== name)).some((error) => error.includes(name)));
  assert.deepEqual(namesFromList('[{"name":"KEY_PEPPER","type":"secret_text"}]'), ["KEY_PEPPER"]);
  assert.deepEqual(namesFromList('\uFEFF[{"name":"KEY_PEPPER"}]'), ["KEY_PEPPER"]);
  assert.throws(() => namesFromList('[{"name":"KEY_PEPPER","value":"do-not-read"}]'));
  assert.throws(() => namesFromList("{}"));
});
test("requires a production environment, HTTPS origin and valid host/email syntax", () => {
  for (const [name, value] of [["ENVIRONMENT", "dev"], ["SITE_ORIGIN", "http://crator.in"],
    ["SITE_ORIGIN", "https://crator.in/"], ["SITE_ORIGIN", "https://crator.in/path"],
      ["ADMIN_HOST", "https://admin.crator.in"], ["ACCESS_TEAM_DOMAIN", "crator.in"], ["ADMIN_EMAILS", "broken"],
        ["EXPORT_CLIENT_IDS", "abc,,def"], ["DEMO_VM_SCANS", "10001"]]) assert.ok(checkConfig(changed(name, value), secrets).length);
});

test("accepts rotation to the spare app public key without inspecting signing secrets", () => {
  assert.deepEqual(checkConfig(changed("ACTIVE_KID", "lic-2026b"), secrets), []);
});

test("keeps provider secrets optional for licensing and requires all three for an open shop", () => {
  assert.deepEqual(checkConfig(config, secrets), []);
  const optional = ["CASHFREE_APP_ID", "CASHFREE_SECRET_KEY", "RESEND_API_KEY"];
  const open = changed("SHOP_OPEN", "true");
  assert.deepEqual(checkConfig(open, [...secrets, ...optional]), []);
  for (const name of optional) {
    assert.ok(checkConfig(open, [...secrets, ...optional.filter(value => value !== name)]).some(error => error.includes(name)));
  }
});

test("requires production Cashfree mode, pinned version and a boolean shop flag", () => {
  for (const [name, values] of [["CASHFREE_MODE", ["sandbox", "", undefined]],
    ["CASHFREE_API_VERSION", ["2025-01-01", "", undefined]], ["SHOP_OPEN", [true, false, "TRUE", "", undefined]]]) {
    for (const value of values) assert.ok(checkConfig(changed(name, value), secrets).some(error => error.startsWith(name)));
  }
});

for (const name of ["SHOP_SITE_ORIGIN", "SHOP_API_ORIGIN"]) test(`${name} requires a real HTTPS origin`, () => {
  for (const value of ["", "http://crator.in", "https://crator.in/", "https://crator.in/path", "https://crator.in?x=1",
    "https://owner:pass@crator.in", "https://crator.in:8443", "https://site.example.invalid"]) {
    assert.ok(checkConfig(changed(name, value), secrets).some(error => error.startsWith(name)));
  }
});

test("secret-name fixture contains shop names without values", () => {
  const require = createRequire(import.meta.url);
  const { readFileSync } = require("node:fs");
  const names = namesFromList(readFileSync(new URL("secret-names.json", import.meta.url), "utf8"));
  for (const name of ["CASHFREE_APP_ID", "CASHFREE_SECRET_KEY", "RESEND_API_KEY"]) assert.ok(names.includes(name));
});

for (const [label, value] of [
  ["missing", undefined], ["empty", ""], ["malformed", "{"], ["null", "null"],
  ["array", "[]"], ["string", '"key"'], ["number", "32"], ["non-string var", publicKeys]
]) test(`LEASE_VERIFY_KEYS refuses ${label}`, () => {
  assert.ok(checkConfig(changed("LEASE_VERIFY_KEYS", value), secrets).some(error => error.startsWith("LEASE_VERIFY_KEYS")));
});

for (const [label, value] of [
  ["non-string", 32], ["invalid base64", "!".repeat(43) + "="],
  ["31 bytes", Buffer.alloc(31).toString("base64")], ["33 bytes", Buffer.alloc(33).toString("base64")],
  ["PKCS8 private key", "MC4CAQAwBQYDK2VwBCIEIA7Ve9OlLEJvipIPIIiMP6xjHjVAmKHQak3486mntExL"],
  ["noncanonical base64", publicKeys["lic-2026a"].slice(0, -2) + "Z="]
]) test(`LEASE_VERIFY_KEYS refuses ${label} public keys`, () => {
  const errors = checkConfig(changed("LEASE_VERIFY_KEYS", JSON.stringify({ ...publicKeys, "lic-2026a": value })), secrets);
  assert.ok(errors.some(error => error.includes("32-byte Ed25519 public key")));
});

test("requires ACTIVE_KID and both app public keys", () => {
  const errors = checkConfig(changed("LEASE_VERIFY_KEYS", JSON.stringify({ "lic-2026b": publicKeys["lic-2026b"] })), secrets);
  assert.ok(errors.some(error => error.includes("contain ACTIVE_KID")));
  assert.ok(errors.some(error => error.includes("include the app public key lic-2026a")));
  assert.ok(checkConfig(changed("LEASE_VERIFY_KEYS", JSON.stringify({ "lic-2026a": publicKeys["lic-2026a"] })), secrets)
    .some(error => error.includes("include the app public key lic-2026b")));
});

for (const kid of ["test-2026a", "TEST-2026a"]) test(`LEASE_VERIFY_KEYS refuses production ${kid}`, () => {
  assert.ok(checkConfig(changed("LEASE_VERIFY_KEYS", JSON.stringify({ ...publicKeys, [kid]: publicKeys["lic-2026a"] })), secrets)
    .some(error => error.includes("must not contain test- kids")));
});

test("requires keys and kids to match src/licensing/keys.py", () => {
  for (const keys of [{ ...publicKeys, "lic-2026a": publicKeys["lic-2026b"] },
    { ...publicKeys, "unknown-2026a": publicKeys["lic-2026a"] }]) {
    assert.ok(checkConfig(changed("LEASE_VERIFY_KEYS", JSON.stringify(keys)), secrets)
      .some(error => error.includes("must match LICENCE_PUBLIC_KEYS")));
  }
});

test("every Wrangler environment has its own app or TEST public keys", () => {
  const require = createRequire(new URL("../../worker/package.json", import.meta.url));
  const { unstable_readConfig } = require("wrangler");
  const configPath = fileURLToPath(new URL("../../worker/wrangler.toml", import.meta.url));
  for (const env of [undefined, "production", "staging", "dev", "test"]) {
    const vars = unstable_readConfig({ config: configPath, ...(env ? { env } : {}) }).vars;
    const keys = JSON.parse(vars.LEASE_VERIFY_KEYS);
    if (!env || env === "production") assert.deepEqual(keys, publicKeys);
    else if (env === "staging") {
      // Staging signs with its own key; the app trusts only lic-* keys, so staging leases never work in it.
      assert.deepEqual(Object.keys(keys), [vars.ACTIVE_KID]);
      assert.match(vars.ACTIVE_KID, /^stg-/);
      assert.equal(Buffer.from(keys[vars.ACTIVE_KID], "base64").length, 32);
      for (const value of Object.values(publicKeys)) assert.ok(!Object.values(keys).includes(value));
    } else {
      const { readFileSync } = require("node:fs");
      const fixtures = JSON.parse(readFileSync(new URL("../../../tests/fixtures/licensing/keys_TEST_licence.json", import.meta.url), "utf8"));
      assert.deepEqual(keys, Object.fromEntries(Object.entries(fixtures).map(([kid, value]) => [kid, value.public_raw_b64])));
      assert.ok(Object.hasOwn(keys, vars.ACTIVE_KID));
    }
  }
});

test("staging uses separate sandbox resources and both environments retain both cron triggers", () => {
  const require = createRequire(new URL("../../worker/package.json", import.meta.url));
  const { unstable_readConfig } = require("wrangler");
  const configPath = fileURLToPath(new URL("../../worker/wrangler.toml", import.meta.url));
  const staging = unstable_readConfig({ config: configPath, env: "staging" });
  const production = unstable_readConfig({ config: configPath, env: "production" });
  assert.equal(staging.name, "crator-licence-staging");
  assert.equal(staging.workers_dev, true);
  assert.equal(staging.vars.ENVIRONMENT, "production");
  assert.equal(staging.vars.CASHFREE_MODE, "sandbox");
  assert.equal(staging.vars.SHOP_OPEN, "true");
  assert.equal(staging.vars.SHOP_SITE_ORIGIN, "https://crator-site-staging.siddharthkandwal-work.workers.dev");
  assert.equal(staging.vars.SHOP_API_ORIGIN, "https://crator-licence-staging.siddharthkandwal-work.workers.dev");
  assert.equal(staging.vars.SITE_ORIGIN, staging.vars.SHOP_SITE_ORIGIN);
  assert.match(staging.d1_databases[0].database_id, /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/);
  assert.notEqual(staging.d1_databases[0].database_id, "00000000-0000-0000-0000-000000000000");
  assert.notEqual(staging.d1_databases[0].database_id, production.d1_databases[0].database_id);
  assert.notEqual(staging.d1_databases[0].database_name, production.d1_databases[0].database_name);
  assert.notEqual(staging.vars.ACTIVE_KID, production.vars.ACTIVE_KID);
  assert.ok(!staging.vars.ADMIN_HOST.endsWith(".workers.dev") && staging.vars.ADMIN_HOST !== production.vars.ADMIN_HOST);
  assert.equal(production.vars.SHOP_OPEN, "false");
  for (const item of [staging, production]) assert.deepEqual(item.triggers.crons, ["17 2 * * *", "*/15 * * * *"]);
});
