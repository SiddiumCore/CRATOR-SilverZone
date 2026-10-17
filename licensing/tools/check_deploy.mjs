import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { pathToFileURL } from "node:url";
export const ranges = {
  SHOP_PRICE_INR_PAISE: [1, Number.MAX_SAFE_INTEGER],
  SHOP_PRICE_USD_CENTS: [1, Number.MAX_SAFE_INTEGER],
  LEASE_DAYS: [1, 365],
  PAID_LEASE_DAYS: [1, 36500],
  OFFLINE_DAYS: [1, 36500],
  DEMO_SCANS: [1, 1e9],
  DEMO_VM_SCANS: [1, 1e9],
  DEMO_DAYS: [1, 3650],
  DEMO_STARTS_PER_DAY: [1, 1e9],
  DEMO_MAX_TICKET: [1, 1e5],
  DEFAULT_MOVES: [0, 1e5]
};
// Read only the app's committed public keys; private signing material is never needed.
const publicKeySource = readFileSync(new URL("../../src/licensing/keys.py", import.meta.url), "utf8");
const publicKeyBlock = publicKeySource.match(/^LICENCE_PUBLIC_KEYS\s*:\s*dict\[str,\s*str\]\s*=\s*(\{[\s\S]*?^\})/m);
if (!publicKeyBlock) throw new Error("Could not read LICENCE_PUBLIC_KEYS from src/licensing/keys.py.");
const licencePublicKeys = JSON.parse(publicKeyBlock[1].replace(/,\s*}/g, "}"));
const devValue = (value) =>
  /(?:^|[.@:/_-])(?:dev|test|localhost|example|invalid)(?:[.@:/_-]|$)|replace|placeholder|changeme|127\.0\.0\.1|0\.0\.0\.0/i.test(value);
const host = (value) => /^(?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,}$/i.test(value);
function gstinChecksumOk(gstin) {
  if (!/^[0-9]{2}[0-9A-Z]{13}$/.test(gstin)) return false;
  const chars = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ";
  let sum = 0;
  for (let i = 0; i < 14; i++) {
    const product = chars.indexOf(gstin[i]) * (i % 2 ? 2 : 1);
    sum += Math.floor(product / 36) + product % 36;
  }
  return chars[(36 - sum % 36) % 36] === gstin[14];
}
export function checkConfig(config, secretNames) {
  const errors = [];
  const vars = config.vars ?? {};
  const db = config.d1_databases?.find((item) => item.binding === "DB");
  if (!db || !/^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i.test(db.database_id ?? "")
    || /^0{8}-0{4}-0{4}-0{4}-0{12}$/.test(db.database_id)) errors.push("Set the real production D1 database id.");
  if (vars.ENVIRONMENT !== "production") errors.push("ENVIRONMENT must be production.");
  if (!vars.ACTIVE_KID || /^test-/i.test(vars.ACTIVE_KID)
    || devValue(vars.ACTIVE_KID)) errors.push("Set a production ACTIVE_KID without the test- prefix.");
  try {
    if (typeof vars.LEASE_VERIFY_KEYS !== "string") throw new Error();
    const keys = JSON.parse(vars.LEASE_VERIFY_KEYS);
    if (!keys || typeof keys !== "object" || Array.isArray(keys)) throw new Error();
    if (!Object.hasOwn(keys, vars.ACTIVE_KID)) errors.push("LEASE_VERIFY_KEYS must contain ACTIVE_KID.");
    for (const [kid, encoded] of Object.entries(keys)) {
      if (typeof encoded !== "string" || !/^[A-Za-z0-9+/]{43}=$/.test(encoded)
        || Buffer.from(encoded, "base64").length !== 32 || Buffer.from(encoded, "base64").toString("base64") !== encoded) {
        errors.push(`LEASE_VERIFY_KEYS ${kid} must be a base64-encoded 32-byte Ed25519 public key.`);
      }
      if (/^test-/i.test(kid)) errors.push("LEASE_VERIFY_KEYS must not contain test- kids in production.");
      if (!Object.hasOwn(licencePublicKeys, kid) || licencePublicKeys[kid] !== encoded) {
        errors.push(`LEASE_VERIFY_KEYS ${kid} must match LICENCE_PUBLIC_KEYS in src/licensing/keys.py.`);
      }
    }
    for (const kid of Object.keys(licencePublicKeys)) {
      if (!Object.hasOwn(keys, kid)) errors.push(`LEASE_VERIFY_KEYS must include the app public key ${kid}.`);
    }
  } catch {
    errors.push("LEASE_VERIFY_KEYS must be a JSON object mapping kids to base64 public keys.");
  }
  for (const [name, [min, max]] of Object.entries(ranges)) {
    const value = String(vars[name] ?? "");
    if (!/^\d+$/.test(value) || !Number.isSafeInteger(Number(value)) || Number(value) < min
      || Number(value) > max) errors.push(`${name} must be an integer from ${min} to ${max}.`);
  }
  if (Number(vars.DEMO_VM_SCANS) > Number(vars.DEMO_SCANS)) errors.push("DEMO_VM_SCANS must not exceed DEMO_SCANS.");
  if (vars.CASHFREE_MODE !== "production") errors.push("CASHFREE_MODE must be production.");
  if (vars.CASHFREE_API_VERSION !== "2026-01-01") errors.push("CASHFREE_API_VERSION must be 2026-01-01.");
  if (!["true", "false"].includes(vars.SHOP_OPEN)) errors.push("SHOP_OPEN must be true or false.");
  if (!["true", "false"].includes(vars.INVOICES_ON)) errors.push("INVOICES_ON must be true or false.");
  if (vars.INVOICES_ON === "true") {
    for (const name of ["SELLER_LEGAL_NAME", "SELLER_TRADE_NAME", "SELLER_ADDRESS", "SELLER_GSTIN",
      "SELLER_STATE_CODE", "SELLER_EMAIL"]) {
      const value = vars[name];
      if (typeof value !== "string" || !value.trim() || value !== value.trim() || value.length > 300
        || !/^[\u0020-\u007e\u00a0-\u00ff]*$/u.test(value)) {
        errors.push(`${name} must be nonempty printable Latin-1 text, at most 300 characters.`);
      }
    }
    if (!gstinChecksumOk(vars.SELLER_GSTIN ?? "")
      || String(vars.SELLER_GSTIN).slice(0, 2) !== vars.SELLER_STATE_CODE) {
      errors.push("SELLER_GSTIN must have a valid checksum and match SELLER_STATE_CODE.");
    }
    if (!["01", "02", "03", "04", "05", "06", "07", "08", "09", "10", "11", "12", "13", "14", "15", "16",
      "17", "18", "19", "20", "21", "22", "23", "24", "26", "27", "29", "30", "31", "32", "33", "34", "35",
      "36", "37", "38", "97"].includes(vars.SELLER_STATE_CODE)) {
      errors.push("SELLER_STATE_CODE must be a GST state code.");
    }
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(vars.SELLER_EMAIL ?? "")) errors.push("SELLER_EMAIL must be valid.");
    if (typeof vars.INVOICE_SAC !== "string" || !/^\d{4,8}$/.test(vars.INVOICE_SAC)) errors.push("INVOICE_SAC must be 4 to 8 digits, confirmed by the CA.");
    if (typeof vars.INVOICE_PREFIX !== "string" || !/^[A-Z]{1,4}$/.test(vars.INVOICE_PREFIX)) errors.push("INVOICE_PREFIX must be 1 to 4 uppercase letters.");
    if (vars.INVOICE_LUT_ARN && (typeof vars.INVOICE_LUT_ARN !== "string"
      || !/^[\u0020-\u007e\u00a0-\u00ff]{1,100}$/u.test(vars.INVOICE_LUT_ARN)
      || vars.INVOICE_LUT_ARN !== vars.INVOICE_LUT_ARN.trim())) errors.push("INVOICE_LUT_ARN must be printable Latin-1, at most 100 characters.");
  }
  for (const name of ["SHOP_SITE_ORIGIN", "SHOP_API_ORIGIN"]) {
    try {
      const origin = new URL(vars[name]);
      if (origin.protocol !== "https:" || vars[name] !== origin.origin || !host(origin.hostname)
        || origin.port || origin.username || origin.password || devValue(vars[name])) throw new Error();
    } catch { errors.push(`${name} must be a production HTTPS origin without a trailing slash.`); }
  }
  for (const name of ["ADMIN_HOST", "SITE_ORIGIN", "ACCESS_TEAM_DOMAIN", "ACCESS_AUD", "ADMIN_EMAILS", "EXPORT_CLIENT_IDS"]) {
    const value = String(vars[name] ?? "").trim();
    if (!value || devValue(value) || value.split(",").some((part) => !part.trim())) errors.push(`Set a real production ${name}.`);
  }
  if (!host(vars.ADMIN_HOST ?? "")) errors.push("ADMIN_HOST must be a hostname without a scheme or port.");
  if (!host(vars.ACCESS_TEAM_DOMAIN ?? "")
    || !String(vars.ACCESS_TEAM_DOMAIN).endsWith(".cloudflareaccess.com")) {
    errors.push("ACCESS_TEAM_DOMAIN must be your Cloudflare Access team hostname.");
  }
  try {
    const site = new URL(vars.SITE_ORIGIN);
    if (site.protocol !== "https:" || !host(site.hostname) || site.port || site.username || site.password
      || site.pathname !== "/" || site.search || site.hash || vars.SITE_ORIGIN.endsWith("/")) throw new Error();
  } catch {
    errors.push("SITE_ORIGIN must be an HTTPS origin without a trailing slash.");
  }
  if (String(vars.ADMIN_EMAILS ?? "").split(",").some((email) => !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.trim()))) {
    errors.push("ADMIN_EMAILS must contain valid email addresses.");
  }
  for (const name of ["SIGNING_KEYS", "KEY_PEPPER",
    "KEY_ENC_KEY"]) if (!secretNames.includes(name)) errors.push(`Upload the required secret named ${name}.`);
  // Optional for licensing. Opening checkout requires payment and delivery credentials.
  if (vars.SHOP_OPEN === "true") {
    for (const name of ["CASHFREE_APP_ID", "CASHFREE_SECRET_KEY", "RESEND_API_KEY"]) {
      if (!secretNames.includes(name)) errors.push(`Upload ${name} before setting SHOP_OPEN=true (optional for licensing).`);
    }
  }
  return errors;
}
export function namesFromList(text) {
  const list = JSON.parse(text.replace(/^\uFEFF/, ""));
  if (!Array.isArray(list)
    || list.some((item) => !item || typeof item.name !== "string" || Object.keys(item).some((key) => !["name", "type"].includes(key)))) {
    throw new Error("Supply only the JSON secret-name list from Wrangler, never secret values.");
  }
  return list.map((item) => item.name);
}
export function run(configPath, namesPath) {
  // Use the already-pinned Wrangler TOML parser; no added package or network call.
  const require = createRequire(new URL("../worker/package.json", import.meta.url));
  const { unstable_readConfig } = require("wrangler");
  const config = unstable_readConfig({ config: configPath, env: "production" });
  return checkConfig(config, namesFromList(readFileSync(namesPath, "utf8")));
}
if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  try {
    if (process.argv.length !== 4) throw new Error("Usage: node licensing/tools/check_deploy.mjs <wrangler.toml> <secret-names.json>");
    const errors = run(process.argv[2], process.argv[3]);
    if (errors.length) {
      console.error(errors.join("\n"));
      process.exitCode = 1;
    } else console.log("Production configuration and required secret names passed. CASHFREE_APP_ID, CASHFREE_SECRET_KEY and "
      + "RESEND_API_KEY are optional for licensing and required when SHOP_OPEN=true. Secret values were not read or checked.");
  } catch (error) {
    console.error(error instanceof Error && error.message.startsWith("Usage:") ? error.message
      : "Could not check deployment. Check the TOML config and the JSON secret-name file.");
    process.exitCode = 1;
  }
}
